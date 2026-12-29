export interface RequestModel {
  method: string
  baseURL: string
  path: string
  query: QueryParam[]
  headers: Header[]
  body: Body
  auth?: Auth
  timeout?: number
}

export interface QueryParam {
  key: string
  value: string
  enabled: boolean
}

export interface Header {
  key: string
  value: string
  enabled: boolean
}

export interface Body {
  mode: 'none' | 'raw' | 'json' | 'formdata' | 'urlencoded' | 'binary'
  raw?: string
  json?: string
  formdata?: FormField[]
  urlencoded?: FormField[]
  binary?: File
}

export interface FormField {
  key: string
  value: string
  type: 'text' | 'file'
  enabled: boolean
}

export interface Auth {
  type: 'none' | 'basic' | 'bearer' | 'api_key'
  username?: string
  password?: string
  token?: string
  key?: string
  value?: string
  addTo?: 'header' | 'query'
}

export class ConverterLoadError extends Error {}

export async function loadConverter() {
  try {
    return await import('curlconverter')
  } catch {
    throw new ConverterLoadError('Unable to load the cURL converter')
  }
}

export class RequestModelParser {
  static async parseCurl(curlCommand: string): Promise<RequestModel> {
    const curlconverter = await loadConverter()
    try {
      const harData = curlconverter.toHarString(curlCommand)
      const har = JSON.parse(harData)
      
      if (!har.log || !har.log.entries || har.log.entries.length === 0) {
        throw new Error('无法解析CURL命令，请检查格式')
      }
      
      const entry = har.log.entries[0]
      const request = entry.request
      
      // console.log('HAR request URL:', request.url)
      // console.log('HAR request queryString:', request.queryString)
      
      const url = new URL(request.url)
      const baseURL = `${url.protocol}//${url.host}`
      const path = url.pathname
      
      const query: QueryParam[] = []
      
      if (request.queryString && request.queryString.length > 0) {
        request.queryString.forEach((param: any) => {
          query.push({ key: param.name, value: param.value || '', enabled: true })
        })
      } else {
        url.searchParams.forEach((value, key) => {
          query.push({ key, value, enabled: true })
        })
      }
      
      // console.log('Parsed URL:', { baseURL, path, search: url.search, searchParams: Array.from(url.searchParams.entries()), query })
      
      const headers: Header[] = []
      
      if (request.cookies && request.cookies.length > 0) {
        const cookieValue = request.cookies
          .map((cookie: any) => `${cookie.name}=${cookie.value}`)
          .join('; ')
        headers.push({ key: 'Cookie', value: cookieValue, enabled: true })
      }
      
      request.headers.forEach((header: any) => {
        headers.push({ key: header.name, value: header.value, enabled: true })
      })
      
      // console.log('HAR headers:', request.headers)
      // console.log('HAR cookies:', request.cookies)
      // console.log('Parsed headers:', headers)
      
      const body: Body = { mode: 'none' }
      if (request.postData) {
        const postData = request.postData
        const contentType = headers.find(h => h.key.toLowerCase() === 'content-type')?.value
        
        if (contentType?.includes('application/json')) {
          body.mode = 'json'
          body.json = postData.text || ''
        } else if (contentType?.includes('application/x-www-form-urlencoded')) {
          body.mode = 'urlencoded'
          body.urlencoded = []
          if (postData.params) {
            postData.params.forEach((param: any) => {
              body.urlencoded?.push({ 
                key: param.name, 
                value: param.value || '', 
                type: 'text', 
                enabled: true 
              })
            })
          }
        } else if (contentType?.includes('multipart/form-data')) {
          body.mode = 'formdata'
          body.formdata = []
          if (postData.params) {
            postData.params.forEach((param: any) => {
              body.formdata?.push({
                key: param.name,
                value: param.value || param.fileName || '',
                type: param.fileName ? 'file' : 'text',
                enabled: true
              })
            })
          }
        } else {
          body.mode = 'raw'
          body.raw = postData.text || ''
        }
      }
      
      return {
        method: request.method || 'GET',
        baseURL,
        path,
        query,
        headers,
        body,
        auth: RequestModelParser.parseAuth(headers),
        timeout: 30000
      }
    } catch {
      // 解析器错误可能包含原始命令、认证头和 Cookie。
      throw new Error('Invalid cURL command')
    }
  }

  static parseAuth(headers: Header[]): Auth | undefined {
    const authHeader = headers.find(h => h.key.toLowerCase() === 'authorization')
    if (authHeader) {
      const value = authHeader.value
      
      if (value.startsWith('Bearer ')) {
        return {
          type: 'bearer',
          token: value.substring(7)
        }
      }
      
      if (value.startsWith('Basic ')) {
        try {
          const decoded = atob(value.substring(6))
          const [username, password] = decoded.split(':')
          return {
            type: 'basic',
            username,
            password
          }
        } catch {
          return undefined
        }
      }
    }
    
    return undefined
  }
  
  static toCurl(model: RequestModel): string {
    const quote = (value: string) => "'" + value.replaceAll("'", "'\\''") + "'"
    const method = model.method.toUpperCase()
    if (!/^[A-Z]+$/.test(method)) throw new Error('Invalid HTTP method')
    const parts = ['curl', '-X', method]
    // 保留环境变量占位符，避免 URL 构造器拒绝 {{baseUrl}} 形式的地址。
    const url = (model.baseURL + model.path).split('#', 1)[0]
    if (!url) throw new Error('Missing request URL')
    const query = new URLSearchParams()
    for (const param of model.query) {
      if (param.enabled && param.key) query.append(param.key, param.value)
    }
    const joiner = url.includes('?') ? '&' : '?'
    parts.push(quote(query.size ? url + joiner + query.toString() : url))
    for (const header of model.headers) {
      if (header.enabled && header.key) parts.push('-H', quote(`${header.key}: ${header.value}`))
    }
    const body = model.body
    if (body.mode === 'raw' || body.mode === 'json') {
      const data = body.mode === 'json' ? body.json : body.raw
      if (data) parts.push('--data-raw', quote(data))
    } else if (body.mode === 'urlencoded') {
      const data = this.toURLSearchParams(model).toString()
      if (data) parts.push('--data-raw', quote(data))
    } else if (body.mode === 'formdata') {
      for (const field of body.formdata || []) {
        if (!field.enabled || !field.key) continue
        const file = field.type === 'file'
        parts.push(file ? '-F' : '--form-string', quote(`${field.key}=${file ? '@' : ''}${field.value}`))
      }
    }
    if (model.timeout) parts.push('--max-time', String(model.timeout / 1000))
    return parts.join(' ')
  }

  static toFormData(model: RequestModel): FormData {
    const formData = new FormData()
    
    if (model.body.mode === 'formdata' && model.body.formdata) {
      model.body.formdata.forEach(field => {
        if (field.enabled && field.key) {
          if (field.type === 'file' && field.value) {
            formData.append(field.key, field.value as any)
          } else {
            formData.append(field.key, field.value)
          }
        }
      })
    }
    
    return formData
  }
  
  static toURLSearchParams(model: RequestModel): URLSearchParams {
    const params = new URLSearchParams()
    
    if (model.body.mode === 'urlencoded' && model.body.urlencoded) {
      model.body.urlencoded.forEach(field => {
        if (field.enabled && field.key) {
          params.append(field.key, field.value)
        }
      })
    }
    
    return params
  }
}
