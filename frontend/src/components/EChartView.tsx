import { useEffect, useRef } from 'react';
import type { EChartsOption } from 'echarts';
import { BarChart, LineChart, PieChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { graphic, init, use, type EChartsType } from 'echarts/core';
import { SVGRenderer } from 'echarts/renderers';
import type { WidgetConfig } from '../types/dashboard';
import { chartPalette } from '../services/bankingWorkbenchApi';

use([BarChart, LineChart, PieChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

interface Props {
  widget: WidgetConfig;
  minHeight?: number;
  dark?: boolean;
}

function tintHex(hex: string, idx: number): string {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex) || idx === 0) return hex;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  const mix = Math.min(0.72, idx * 0.16);
  return `#${Math.round(r + (255 - r) * mix).toString(16).padStart(2, '0')}${Math.round(g + (255 - g) * mix).toString(16).padStart(2, '0')}${Math.round(b + (255 - b) * mix).toString(16).padStart(2, '0')}`;
}

function formatCompactNum(val: number): string {
  const abs = Math.abs(val);
  if (abs >= 1e9) return `${(val / 1e9).toFixed(abs >= 1e10 ? 1 : 2)}B`;
  if (abs >= 1e6) return `${(val / 1e6).toFixed(abs >= 1e7 ? 1 : 2)}M`;
  if (abs >= 1e3) return `${(val / 1e3).toFixed(abs >= 1e4 ? 0 : 1)}K`;
  return Number.isInteger(val) ? String(val) : val.toFixed(2);
}

function hexToRgba(hex: string, alpha: number): string {
  if (!/^#[0-9a-f]{6}$/i.test(hex)) return hex;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function buildOption(widget: WidgetConfig, isDark: boolean): EChartsOption {
  const unit = widget.valueUnit ? ` ${widget.valueUnit}` : '';
  const disp = widget.displayOptions;
  const showLabels = Boolean(disp?.showLabels);
  const showLegend = disp?.showLegend ?? true;
  const showGrid = disp?.showGrid ?? true;
  const smoothLine = disp?.smoothLine ?? true;
  const areaFill = disp?.areaFill ?? true;

  const axisColor = isDark ? '#d4d5dc' : '#3f414b';
  const gridColor = isDark ? 'rgba(226, 229, 237, .16)' : 'rgba(114, 118, 130, .18)';
  const borderColor = isDark ? '#111113' : '#ffffff';
  const tooltipBg = isDark ? 'rgba(24, 24, 27, 0.96)' : 'rgba(9, 9, 11, 0.94)';
  const tooltipBorder = isDark ? '#3f3f46' : '#27272a';
  const compactAxisFmt = (val: number) => formatCompactNum(val);
  const denseXAxis = widget.labels.length > 7 && widget.labels.some(label => label.length > 4);
  const categoryLabels = {
    fontSize: 12, color: axisColor, rotate: denseXAxis ? 25 : 0, hideOverlap: true,
    width: 92, overflow: 'truncate' as const, margin: 12,
  };
  const palette = chartPalette(isDark, widget.monochrome);
  const stops = widget.gradient?.filter(hex => /^#[0-9a-f]{6}$/i.test(hex)) ?? [];
  const dir = widget.gradientDirection;
  const spread = widget.gradientSpread;
  const gradient = (horizontal: boolean) => {
    if (stops.length < 2) return undefined;
    const isDiagonal = dir === 'diagonal';
    const isHoriz = dir ? dir === 'horizontal' : horizontal;
    const x2 = isDiagonal || isHoriz ? 1 : 0;
    const y2 = isDiagonal || !isHoriz ? 1 : 0;
    return new graphic.LinearGradient(
      0, 0, x2, y2,
      stops.map((color, index) => ({ color, offset: index / (stops.length - 1) })),
    );
  };
  const interpolateStop = (t: number): string => {
    if (stops.length < 2) return stops[0] ?? palette[0];
    const scaled = Math.max(0, Math.min(1, t)) * (stops.length - 1);
    const lo = Math.floor(scaled);
    const hi = Math.min(stops.length - 1, lo + 1);
    const f = scaled - lo;
    const a = stops[lo], b = stops[hi];
    const ch = (s: string, i: number) => parseInt(s.slice(i, i + 2), 16);
    const mix = (i: number) => Math.round(ch(a, i) + (ch(b, i) - ch(a, i)) * f).toString(16).padStart(2, '0');
    return `#${mix(1)}${mix(3)}${mix(5)}`;
  };
  const verticalFill = gradient(false);
  const horizontalFill = gradient(true);
  // Ramp colors smoothly across bars when explicitly requested or when gradient runs perpendicular to bars.
  const barRampAcross = (isHorizontalBar: boolean) =>
    stops.length >= 2 && (spread === 'across' || (!spread && (isHorizontalBar ? dir === 'vertical' : dir === 'horizontal')));
  const barDatum = (values: number[], isHorizontalBar: boolean) =>
    barRampAcross(isHorizontalBar)
      ? values.map((value, idx) => ({
          value,
          itemStyle: { color: interpolateStop(values.length > 1 ? idx / (values.length - 1) : 0) },
        }))
      : values;

  // Reveal the finished plot once in CSS. Repainting every SVG mark on
  // every frame stalls input when several reports arrive at once.
  const anim: Partial<EChartsOption> = { animation: false };

  const tooltipBase = {
    confine: true,
    renderMode: 'richText' as const,
    backgroundColor: tooltipBg,
    borderColor: tooltipBorder,
    borderWidth: 1,
    padding: [8, 12],
    extraCssText: 'box-shadow: 0 10px 26px rgba(0, 0, 0, 0.24); border-radius: 6px;',
    textStyle: { color: '#fafafa', fontSize: 14, fontFamily: "'SF Pro Display', system-ui, -apple-system, sans-serif" },
  };

  if (widget.chartType === 'donut') {
    const donutTotal = (widget.series[0]?.data ?? []).reduce((sum, v) => sum + (Number.isFinite(v) ? v : 0), 0);
    const data = widget.labels.map((name, i) => ({
      name,
      value: widget.series[0]?.data[i] ?? 0,
      itemStyle: {
        color: widget.seriesColors?.[i]
          ?? (stops.length > 1
            ? (widget.labels.length > 1 && spread !== 'inside' ? interpolateStop(i / (widget.labels.length - 1)) : horizontalFill)
            : (widget.colorOverride ? tintHex(widget.colorOverride, i) : palette[i % palette.length])),
      },
    }));
    return {
      ...anim,
      tooltip: {
        ...tooltipBase,
        trigger: 'item',
        formatter: (params: unknown) => {
          const p = params as { name?: string; value?: number; percent?: number };
          return `${p.name ?? ''}\n${Number(p.value ?? 0).toLocaleString()}${unit} (${p.percent ?? 0}%)`;
        },
      },
      legend: { type:'scroll', show: showLegend, bottom: 0, textStyle: { fontSize: 13, color: axisColor }, itemWidth: 10, itemHeight: 10, itemGap: 12 },
      series: [
        {
          type: 'pie',
          radius: ['52%', '76%'],
          center: ['50%', showLegend ? '43%' : '50%'],
          padAngle: 2,
          avoidLabelOverlap: true,
          itemStyle: { borderRadius: 4, borderColor, borderWidth: 2 },
          label: { show: showLabels, formatter: '{b}: {d}%', fontSize: 12, color: axisColor },
          emphasis: { scale: true, scaleSize: 6 },
          data,
        },
        {
          type: 'pie',
          radius: ['0%', '45%'],
          center: ['50%', showLegend ? '43%' : '50%'],
          silent: true,
          label: {
            show: true,
            position: 'center',
            formatter: `{t|${formatCompactNum(donutTotal)}}\n{s|Total}`,
            rich: {
              t: { fontSize: 17, fontWeight: 700, color: isDark ? '#fafafa' : '#09090b', lineHeight: 20 },
              s: { fontSize: 12, color: axisColor, lineHeight: 14 },
            },
          },
          itemStyle: { color: 'transparent' },
          data: [{ value: 1, name: '' }],
        },
      ],
    };
  }

  if (widget.chartType === 'horizontal-bar') {
    const showKey = showLegend && widget.series.length > 1;
    const labeled = disp?.showLabels ?? widget.series.length === 1;
    return {
      ...anim,
      tooltip: { ...tooltipBase, trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: {type:'scroll', show:showKey,bottom:0,textStyle:{fontSize:12,color:axisColor},itemWidth:10,itemHeight:10},
      grid: { left: 8, right: labeled ? 66 : 15, top: 8, bottom: showKey ? 34 : 12, containLabel: true },
      xAxis: {
        type: 'value',
        axisLabel: { fontSize: 12, color: axisColor, formatter: compactAxisFmt },
        splitLine: { show: showGrid, lineStyle: { type: 'dashed', color: gridColor } },
      },
      yAxis: {
        type: 'category',
        inverse: true,
        data: widget.labels,
        axisLine: { lineStyle: { color: gridColor } },
        axisTick: { show: false },
        axisLabel: { fontSize: 12, hideOverlap:true, color: isDark ? '#e4e4e7' : '#18181b', width: 95, overflow: 'truncate' },
      },
      series: widget.series.map((s,index) => ({
          name: s.name,
          type: 'bar',
          barMaxWidth: 20,
          itemStyle: {color:widget.seriesColors?.[index] ?? (barRampAcross(true) ? s.color : horizontalFill ?? s.color),borderRadius:[0,5,5,0]},
          labelLayout: {hideOverlap:true},
          label: {
            show: labeled,
            position: 'right',
            formatter: (params: unknown) => `${formatCompactNum(Number((params as { value?: number }).value ?? 0))}${unit}`,
            fontSize: 12,
            color: axisColor,
            fontWeight: 600,
          },
          data: widget.seriesColors?.[index] ? s.data : barDatum(s.data,true),
      })),
    };
  }

  if (widget.chartType === 'line') {
    return {
      ...anim,
      tooltip: { ...tooltipBase, trigger: 'axis' },
      legend: { type:'scroll', show: showLegend, bottom: 0, textStyle: { fontSize: 13, color: axisColor }, itemWidth: 12, itemHeight: 3 },
      grid: { left: 12, right: 18, top: 18, bottom: showLegend ? 38 : (denseXAxis ? 34 : 20), containLabel: true },
      xAxis: {
        type: 'category',
        data: widget.labels,
        axisLine: { lineStyle: { color: gridColor } },
        axisTick: { show: false },
        axisLabel: categoryLabels,
      },
      yAxis: {
        type: 'value',
        axisLabel: { fontSize: 12, color: axisColor, formatter: compactAxisFmt },
        splitLine: { show: showGrid, lineStyle: { type: 'dashed', color: gridColor } },
      },
      series: widget.series.map((s, idx) => {
        const lineColor = widget.seriesColors?.[idx] ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length]);
        const seriesGrad = stops.length >= 2 && widget.series.length > 1 && spread !== 'inside'
          ? interpolateStop(idx / (widget.series.length - 1))
          : undefined;
        const baseAreaHex = seriesGrad ?? (stops.length >= 2 ? stops[0] : lineColor);
        const softArea = stops.length >= 2 && !seriesGrad
          ? new graphic.LinearGradient(
              0, 0, dir === 'horizontal' ? 1 : 0, dir === 'horizontal' ? 0 : 1,
              stops.map((c, i) => ({
                color: hexToRgba(c, dir === 'horizontal' ? 0.28 : Math.max(0.04, 0.34 - (i / Math.max(1, stops.length - 1)) * 0.26)),
                offset: i / (stops.length - 1),
              })),
            )
          : new graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: hexToRgba(baseAreaHex, seriesGrad ? 0.24 : 0.14) },
              { offset: 1, color: hexToRgba(baseAreaHex, 0.01) },
            ]);
        return {
          name: s.name,
          type: 'line',
          smooth: smoothLine ? 0.35 : false,
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { width: 2.5, color: widget.seriesColors?.[idx] ?? seriesGrad ?? horizontalFill ?? lineColor },
          itemStyle: { color: widget.seriesColors?.[idx] ?? seriesGrad ?? stops[0] ?? lineColor, borderColor, borderWidth: 1.5 },
          label: { show: showLabels, position: 'top', formatter: (params: unknown) => `${formatCompactNum(Number((params as { value?: number }).value ?? 0))}${unit}`, fontSize: 11, color: axisColor },
          areaStyle: areaFill ? { color: softArea } : undefined,
          data: !widget.seriesColors?.[idx] && !seriesGrad && stops.length >= 2
            ? s.data.map((value, ptIdx) => ({
                value,
                itemStyle: { color: interpolateStop(s.data.length > 1 ? ptIdx / (s.data.length - 1) : 0), borderColor, borderWidth: 1.5 },
              }))
            : s.data,
        };
      }),
    };
  }

  if (widget.chartType === 'stacked-bar') {
    return {
      ...anim,
      tooltip: { ...tooltipBase, trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { type:'scroll', show: showLegend, bottom: 0, textStyle: { fontSize: 13, color: axisColor }, itemWidth: 10, itemHeight: 10 },
      grid: { left: 10, right: 16, top: 16, bottom: showLegend ? 34 : 18, containLabel: true },
      xAxis: { type: 'category', data: widget.labels, axisLine: { lineStyle: { color: gridColor } }, axisLabel: categoryLabels },
      yAxis: { type: 'value', axisLabel: { fontSize: 12, color: axisColor, formatter: compactAxisFmt }, splitLine: { show: showGrid, lineStyle: { color: gridColor } } },
      series: widget.series.map((s, idx) => ({
        name: s.name,
        type: 'bar',
        stack: 'total',
        barMaxWidth: 32,
        label: { show: showLabels, fontSize: 11, color: '#fafafa' },
        itemStyle: {
          color: widget.seriesColors?.[idx]
            ?? (stops.length >= 2 && widget.series.length > 1
              ? interpolateStop(idx / (widget.series.length - 1))
              : verticalFill ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length])),
        },
        data: s.data,
      })),
    };
  }

  if (widget.chartType === 'combo') {
    return {
      ...anim,
      tooltip: { ...tooltipBase, trigger: 'axis' },
      legend: { type:'scroll', show: showLegend, bottom: 0, textStyle: { fontSize: 13, color: axisColor }, itemWidth: 10, itemHeight: 10 },
      grid: { left: 10, right: 16, top: 18, bottom: showLegend ? 34 : 18, containLabel: true },
      xAxis: { type: 'category', data: widget.labels, axisLine: { lineStyle: { color: gridColor } }, axisLabel: categoryLabels },
      yAxis: [
        { type: 'value', axisLabel: { fontSize: 12, color: axisColor, formatter: compactAxisFmt }, splitLine: { show: showGrid, lineStyle: { color: gridColor } } },
        { type: 'value', axisLabel: { fontSize: 12, color: axisColor, formatter: compactAxisFmt }, splitLine: { show: false } },
      ],
      series: widget.series.map((s, idx) => {
        const c = widget.seriesColors?.[idx] ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length]);
        return s.type === 'line'
          ? {
              name: s.name,
              type: 'line',
              yAxisIndex: 1,
              smooth: smoothLine ? 0.35 : false,
              symbolSize: 5,
              label: { show: showLabels, position: 'top', fontSize: 11, color: axisColor },
              lineStyle: { width: 2, color: widget.seriesColors?.[idx] ?? horizontalFill ?? c },
              itemStyle: { color: widget.seriesColors?.[idx] ?? stops[0] ?? c },
              data: s.data,
            }
          : {
              name: s.name,
              type: 'bar',
              barMaxWidth: 26,
              label: { show: showLabels, position: 'top', fontSize: 11, color: axisColor },
              itemStyle: { color: widget.seriesColors?.[idx] ?? verticalFill ?? c, borderRadius: [3, 3, 0, 0] },
              data: s.data,
            };
      }),
    };
  }

  return {
    ...anim,
    tooltip: { ...tooltipBase, trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { type:'scroll', show: showLegend, bottom: 0, textStyle: { fontSize: 13, color: axisColor }, itemWidth: 10, itemHeight: 10 },
    grid: { left: 12, right: 18, top: 20, bottom: showLegend ? 38 : (denseXAxis ? 34 : 20), containLabel: true },
    xAxis: {
      type: 'category',
      data: widget.labels,
      axisLine: { lineStyle: { color: gridColor } },
      axisTick: { show: false },
      axisLabel: categoryLabels,
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontSize: 12, color: axisColor, formatter: compactAxisFmt },
      splitLine: { show: showGrid, lineStyle: { type: 'dashed', color: gridColor } },
    },
    series: widget.series.map((s, idx) => {
      const seriesRamp = stops.length >= 2 && widget.series.length > 1 && spread !== 'inside' && !barRampAcross(false)
        ? interpolateStop(idx / (widget.series.length - 1))
        : undefined;
      return {
        name: s.name,
        type: 'bar',
        barMaxWidth: 32,
        label: {
          show: showLabels,
          position: 'top',
          formatter: (params: unknown) => `${formatCompactNum(Number((params as { value?: number }).value ?? 0))}${unit}`,
          fontSize: 11,
          color: axisColor,
          fontWeight: 600,
        },
        itemStyle: {
          color: widget.seriesColors?.[idx]
            ?? seriesRamp
            ?? (barRampAcross(false) ? undefined : verticalFill)
            ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length]),
          borderRadius: [5, 5, 0, 0],
        },
        data: widget.seriesColors?.[idx] || seriesRamp ? s.data : barDatum(s.data, false),
      };
    }),
  };
}

export function EChartView({ widget, minHeight = 200, dark = false }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<EChartsType | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    if (!chartRef.current) {
      // Reports are bounded. Vector charts keep text crisp without allocating
      // a separate high-DPI canvas bitmap on every desktop and mobile tile.
      chartRef.current = init(el, undefined, { renderer: 'svg' });
    }
    chartRef.current.setOption(buildOption(widget, dark), { notMerge: true });

    const observer = new ResizeObserver(([entry]) => {
      const chart = chartRef.current;
      const { width, height } = entry.contentRect;
      if (!chart || !width || !height) return;
      if (Math.abs(chart.getWidth()-width) >= 1 || Math.abs(chart.getHeight()-height) >= 1) chart.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, [widget, dark]);

  useEffect(() => {
    return () => {
      chartRef.current?.dispose();
      chartRef.current = null;
    };
  }, []);

  return <div role="img" aria-label={widget.title + ' chart. Select Table to inspect all values.'} ref={containerRef} style={{ width: '100%', height: '100%', minHeight, flex: 1 }} />;
}
