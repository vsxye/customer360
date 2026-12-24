export type DashboardId =
  | 'all-scope'
  | 'customer-360'
  | 'ceo'
  | 'cfo'
  | 'rm'
  | 'head-of-business'
  | 'marketing'
  | 'credit'
  | 'agency-banking';

export type ChartType =
  | 'bar'
  | 'horizontal-bar'
  | 'line'
  | 'combo'
  | 'stacked-bar'
  | 'donut'
  | 'table';

export interface ChartSeries {
  name: string;
  color: string;
  data: number[];
  type?: 'bar' | 'line';
}

export interface ChartDisplayOptions {
  category?: string;
  measure?: string;
  showLabels?: boolean;
  showLegend?: boolean;
  showGrid?: boolean;
  smoothLine?: boolean;
  areaFill?: boolean;
  sortOrder?: 'none' | 'asc' | 'desc' | 'alpha';
  topN?: number;
  onlySeries?: string;
  excludeSeries?: string[];
}

export interface WidgetConfig {
  id: string;
  title: string;
  chartType: ChartType;
  monochrome?: boolean;
  labels: string[];
  series: ChartSeries[];
  valueUnit?: string;
  colorOverride?: string;
  gradient?: string[];
  gradientDirection?: 'horizontal' | 'vertical' | 'diagonal';
  gradientSpread?: 'inside' | 'across';
  seriesColors?: Record<number, string>;
  displayOptions?: ChartDisplayOptions;
}
