import { use } from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

use([CanvasRenderer, GridComponent, LegendComponent, TooltipComponent, BarChart, LineChart, PieChart])

export { init, graphic } from 'echarts/core'
