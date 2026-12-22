import { useEffect, useRef } from 'react';
import type { EChartsOption } from 'echarts';
import { BarChart, LineChart, PieChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { graphic, init, use, type EChartsType } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import type { WidgetConfig } from '../types/dashboard';
import { getMonochromePalette } from '../services/bankingWorkbenchApi';

use([BarChart, LineChart, PieChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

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

function buildOption(widget: WidgetConfig, isDark: boolean): EChartsOption {
  const unit = widget.valueUnit ? ` ${widget.valueUnit}` : '';
  const disp = widget.displayOptions;
  const showLabels = Boolean(disp?.showLabels);
  const showLegend = disp?.showLegend ?? true;
  const showGrid = disp?.showGrid ?? true;
  const smoothLine = disp?.smoothLine ?? true;
  const areaFill = disp?.areaFill ?? true;

  const reducedMotion =
    typeof document !== 'undefined' &&
    (document.documentElement.dataset.motion === 'reduced' ||
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches);

  const axisColor = isDark ? '#a1a1aa' : '#52525b';
  const gridColor = isDark ? '#27272a' : '#e4e4e7';
  const borderColor = isDark ? '#111113' : '#ffffff';
  const tooltipBg = isDark ? '#18181b' : '#09090b';
  const tooltipBorder = isDark ? '#3f3f46' : '#27272a';
  const palette = getMonochromePalette(isDark);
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

  const anim: Partial<EChartsOption> = reducedMotion
    ? { animation: false }
    : {
        animation: true,
        animationDuration: 760,
        animationEasing: 'cubicOut',
        animationDurationUpdate: 480,
        animationEasingUpdate: 'cubicOut',
        animationDelay: (idx: number) => Math.min(idx * 48, 420),
      };

  const tooltipBase = {
    renderMode: 'richText' as const,
    backgroundColor: tooltipBg,
    borderColor: tooltipBorder,
    borderWidth: 1,
    textStyle: { color: '#fafafa', fontSize: 12, fontFamily: 'system-ui, -apple-system, sans-serif' },
  };

  if (widget.chartType === 'donut') {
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
      tooltip: { ...tooltipBase, trigger: 'item', formatter: `{b}: {c}${unit} ({d}%)` },
      legend: { show: showLegend, bottom: 0, textStyle: { fontSize: 11, color: axisColor }, itemWidth: 10, itemHeight: 10 },
      series: [
        {
          type: 'pie',
          radius: ['48%', '74%'],
          center: ['50%', showLegend ? '43%' : '50%'],
          avoidLabelOverlap: true,
          animationType: 'expansion',
          animationEasing: 'cubicOut',
          animationDuration: reducedMotion ? 0 : 880,
          itemStyle: { borderRadius: 2, borderColor, borderWidth: 2 },
          label: { show: showLabels, formatter: '{b}: {d}%', fontSize: 10, color: axisColor },
          emphasis: { scale: true, scaleSize: 5 },
          data,
        },
      ],
    };
  }

  if (widget.chartType === 'horizontal-bar') {
    const s = widget.series[0];
    const barColor = widget.seriesColors?.[0] ?? widget.colorOverride ?? s?.color ?? palette[0];
    return {
      ...anim,
      tooltip: { ...tooltipBase, trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 10, right: 42, top: 10, bottom: 18, containLabel: true },
      xAxis: { type: 'value', axisLabel: { fontSize: 10, color: axisColor }, splitLine: { show: showGrid, lineStyle: { type: 'solid', color: gridColor } } },
      yAxis: {
        type: 'category',
        inverse: true,
        data: widget.labels,
        axisLine: { lineStyle: { color: gridColor } },
        axisLabel: { fontSize: 11, color: isDark ? '#e4e4e7' : '#18181b', width: 120, overflow: 'truncate' },
      },
      series: [
        {
          name: s?.name ?? 'Value',
          type: 'bar',
          barMaxWidth: 18,
          itemStyle: { color: widget.seriesColors?.[0] ?? (barRampAcross(true) ? barColor : horizontalFill ?? barColor), borderRadius: [0, 3, 3, 0] },
          label: { show: disp?.showLabels ?? true, position: 'right', formatter: `{c}${unit}`, fontSize: 10, color: axisColor, fontWeight: 600 },
          data: widget.seriesColors?.[0] ? (s?.data ?? []) : barDatum(s?.data ?? [], true),
        },
      ],
    };
  }

  if (widget.chartType === 'line') {
    return {
      ...anim,
      tooltip: { ...tooltipBase, trigger: 'axis' },
      legend: { show: showLegend, bottom: 0, textStyle: { fontSize: 11, color: axisColor }, itemWidth: 12, itemHeight: 3 },
      grid: { left: 10, right: 16, top: 16, bottom: showLegend ? 34 : 18, containLabel: true },
      xAxis: { type: 'category', data: widget.labels, axisLine: { lineStyle: { color: gridColor } }, axisLabel: { fontSize: 10, color: axisColor } },
      yAxis: { type: 'value', axisLabel: { fontSize: 10, color: axisColor }, splitLine: { show: showGrid, lineStyle: { color: gridColor } } },
      series: widget.series.map((s, idx) => {
        const lineColor = widget.seriesColors?.[idx] ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length]);
        const seriesGrad = stops.length >= 2 && widget.series.length > 1 && spread !== 'inside'
          ? interpolateStop(idx / (widget.series.length - 1))
          : undefined;
        return {
          name: s.name,
          type: 'line',
          smooth: smoothLine ? 0.35 : false,
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { width: 2.5, color: widget.seriesColors?.[idx] ?? seriesGrad ?? horizontalFill ?? lineColor },
          itemStyle: { color: widget.seriesColors?.[idx] ?? seriesGrad ?? stops[0] ?? lineColor },
          label: { show: showLabels, position: 'top', formatter: `{c}${unit}`, fontSize: 9, color: axisColor },
          areaStyle: areaFill ? { color: seriesGrad ?? verticalFill ?? lineColor, opacity: (seriesGrad || verticalFill) ? 0.32 : 0.06 } : undefined,
          data: !widget.seriesColors?.[idx] && !seriesGrad && stops.length >= 2
            ? s.data.map((value, ptIdx) => ({
                value,
                itemStyle: { color: interpolateStop(s.data.length > 1 ? ptIdx / (s.data.length - 1) : 0) },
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
      legend: { show: showLegend, bottom: 0, textStyle: { fontSize: 11, color: axisColor }, itemWidth: 10, itemHeight: 10 },
      grid: { left: 10, right: 16, top: 16, bottom: showLegend ? 34 : 18, containLabel: true },
      xAxis: { type: 'category', data: widget.labels, axisLine: { lineStyle: { color: gridColor } }, axisLabel: { fontSize: 10, color: axisColor } },
      yAxis: { type: 'value', axisLabel: { fontSize: 10, color: axisColor }, splitLine: { show: showGrid, lineStyle: { color: gridColor } } },
      series: widget.series.map((s, idx) => ({
        name: s.name,
        type: 'bar',
        stack: 'total',
        barMaxWidth: 32,
        label: { show: showLabels, fontSize: 9, color: '#fafafa' },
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
      legend: { show: showLegend, bottom: 0, textStyle: { fontSize: 11, color: axisColor }, itemWidth: 10, itemHeight: 10 },
      grid: { left: 10, right: 16, top: 18, bottom: showLegend ? 34 : 18, containLabel: true },
      xAxis: { type: 'category', data: widget.labels, axisLine: { lineStyle: { color: gridColor } }, axisLabel: { fontSize: 10, color: axisColor } },
      yAxis: [
        { type: 'value', axisLabel: { fontSize: 10, color: axisColor }, splitLine: { show: showGrid, lineStyle: { color: gridColor } } },
        { type: 'value', axisLabel: { fontSize: 10, color: axisColor }, splitLine: { show: false } },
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
              label: { show: showLabels, position: 'top', fontSize: 9, color: axisColor },
              lineStyle: { width: 2, color: widget.seriesColors?.[idx] ?? horizontalFill ?? c },
              itemStyle: { color: widget.seriesColors?.[idx] ?? stops[0] ?? c },
              data: s.data,
            }
          : {
              name: s.name,
              type: 'bar',
              barMaxWidth: 26,
              label: { show: showLabels, position: 'top', fontSize: 9, color: axisColor },
              itemStyle: { color: widget.seriesColors?.[idx] ?? verticalFill ?? c, borderRadius: [3, 3, 0, 0] },
              data: s.data,
            };
      }),
    };
  }

  return {
    ...anim,
    tooltip: { ...tooltipBase, trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { show: showLegend, bottom: 0, textStyle: { fontSize: 11, color: axisColor }, itemWidth: 10, itemHeight: 10 },
    grid: { left: 10, right: 16, top: 18, bottom: showLegend ? 34 : 18, containLabel: true },
    xAxis: { type: 'category', data: widget.labels, axisLine: { lineStyle: { color: gridColor } }, axisLabel: { fontSize: 10, color: axisColor } },
    yAxis: { type: 'value', axisLabel: { fontSize: 10, color: axisColor }, splitLine: { show: showGrid, lineStyle: { color: gridColor } } },
    series: widget.series.map((s, idx) => {
      const seriesRamp = stops.length >= 2 && widget.series.length > 1 && !barRampAcross(false)
        ? interpolateStop(idx / (widget.series.length - 1))
        : undefined;
      return {
        name: s.name,
        type: 'bar',
        barMaxWidth: 28,
        label: { show: showLabels, position: 'top', formatter: `{c}${unit}`, fontSize: 9, color: axisColor },
        itemStyle: {
          color: widget.seriesColors?.[idx]
            ?? seriesRamp
            ?? (barRampAcross(false) ? undefined : verticalFill)
            ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length]),
          borderRadius: [3, 3, 0, 0],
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
      chartRef.current = init(el);
    }
    chartRef.current.setOption(buildOption(widget, dark), { notMerge: true });

    const observer = new ResizeObserver(() => chartRef.current?.resize());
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

  return <div ref={containerRef} style={{ width: '100%', height: '100%', minHeight, flex: 1 }} />;
}
