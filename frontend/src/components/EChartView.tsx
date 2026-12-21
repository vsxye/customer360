import { useEffect, useRef } from 'react';
import * as echarts from 'echarts';
import type { WidgetConfig } from '../types/dashboard';
import { getMonochromePalette } from '../services/bankingWorkbenchApi';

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

function buildOption(widget: WidgetConfig, isDark: boolean): echarts.EChartsOption {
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

  const anim: Partial<echarts.EChartsOption> = reducedMotion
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
          ?? (widget.colorOverride ? tintHex(widget.colorOverride, i) : palette[i % palette.length]),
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
          itemStyle: { color: barColor, borderRadius: [0, 3, 3, 0] },
          label: { show: disp?.showLabels ?? true, position: 'right', formatter: `{c}${unit}`, fontSize: 10, color: axisColor, fontWeight: 600 },
          data: s?.data ?? [],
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
        return {
          name: s.name,
          type: 'line',
          smooth: smoothLine ? 0.35 : false,
          symbol: 'circle',
          symbolSize: 5,
          lineStyle: { width: 2, color: lineColor },
          itemStyle: { color: lineColor },
          label: { show: showLabels, position: 'top', formatter: `{c}${unit}`, fontSize: 9, color: axisColor },
          areaStyle: areaFill ? { color: lineColor, opacity: 0.06 } : undefined,
          data: s.data,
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
        itemStyle: { color: widget.seriesColors?.[idx] ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length]) },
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
              lineStyle: { width: 2, color: c },
              itemStyle: { color: c },
              data: s.data,
            }
          : {
              name: s.name,
              type: 'bar',
              barMaxWidth: 26,
              label: { show: showLabels, position: 'top', fontSize: 9, color: axisColor },
              itemStyle: { color: c, borderRadius: [3, 3, 0, 0] },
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
    series: widget.series.map((s, idx) => ({
      name: s.name,
      type: 'bar',
      barMaxWidth: 28,
      label: { show: showLabels, position: 'top', formatter: `{c}${unit}`, fontSize: 9, color: axisColor },
      itemStyle: {
        color: widget.seriesColors?.[idx] ?? (widget.colorOverride ? tintHex(widget.colorOverride, idx) : s.color || palette[idx % palette.length]),
        borderRadius: [3, 3, 0, 0],
      },
      data: s.data,
    })),
  };
}

export function EChartView({ widget, minHeight = 200, dark = false }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    if (!chartRef.current) {
      chartRef.current = echarts.init(el);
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
