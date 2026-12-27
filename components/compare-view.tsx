'use client'

import { useUi } from '@/components/visos-zh/language'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Badge } from '@/components/ui/badge'
import { GitCompare, ArrowRight, TrendingUp, TrendingDown, Minus, RefreshCw, Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Dataset } from '@/app/page'
import { toast } from 'sonner'

interface CompareViewProps {
  datasets: Dataset[]
  apiUrl: string
}

interface DatasetStats {
  total_images: number
  total_annotations: number
  class_distribution: Record<string, number>
  splits: Record<string, number>
  avg_annotations_per_image: number
  classes: Record<string, any>
}

export function CompareView({ datasets, apiUrl }: CompareViewProps) {
  const ui = useUi()
  const [datasetA, setDatasetA] = useState('')
  const [datasetB, setDatasetB] = useState('')
  const [statsA, setStatsA] = useState<DatasetStats | null>(null)
  const [statsB, setStatsB] = useState<DatasetStats | null>(null)
  const [isLoading, setIsLoading] = useState(false)

  const fetchStats = async (id: string): Promise<DatasetStats | null> => {
    const res = await fetch(`${apiUrl}/api/datasets/${id}/stats`)
    if (!res.ok) return null
    return res.json()
  }

  const runComparison = async () => {
    if (!datasetA || !datasetB) {
      toast.error('请选择两个数据集进行对比')
      return
    }
    if (datasetA === datasetB) {
      toast.error('请选择两个不同的数据集')
      return
    }
    setIsLoading(true)
    try {
      const [a, b] = await Promise.all([fetchStats(datasetA), fetchStats(datasetB)])
      setStatsA(a)
      setStatsB(b)
    } catch {
      toast.error('获取统计数据失败')
    } finally {
      setIsLoading(false)
    }
  }

  const delta = (a: number, b: number) => {
    const diff = b - a
    const pct = a !== 0 ? ((diff / a) * 100).toFixed(1) : '∞'
    return { diff, pct, positive: diff > 0 }
  }

  const nameOf = (id: string) => datasets.find(d => d.id === id)?.name || id

  // All classes across both datasets
  const allClasses = [...new Set([
    ...Object.keys(statsA?.class_distribution || {}),
    ...Object.keys(statsB?.class_distribution || {})
  ])].sort()

  const DeltaBadge = ({ a, b, lowerBetter = false }: { a: number; b: number; lowerBetter?: boolean }) => {
    const d = delta(a, b)
    if (d.diff === 0) return <Badge variant="secondary" className="text-xs gap-1"><Minus className="w-3 h-3" />{ui("相同", "same")}</Badge>
    const good = lowerBetter ? !d.positive : d.positive
    return (
      <Badge variant={good ? 'default' : 'destructive'} className="text-xs gap-1">
        {d.positive ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
        {d.positive ? '+' : ''}{d.diff.toLocaleString()} ({d.pct}%)
      </Badge>
    )
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">{ui("数据集对比", "Dataset Comparison")}</h2>
        <p className="text-muted-foreground text-sm mt-1">{ui("并排对比两个数据集的统计指标与分布差异", "Compare stats between two datasets side-by-side")}</p>
      </div>

      {/* Dataset selectors */}
      <Card>
        <CardContent className="pt-5">
          <div className="flex items-center gap-4 flex-wrap">
            <div className="flex-1 min-w-[200px]">
              <label className="text-xs text-muted-foreground mb-1 block">{ui("数据集 A", "Dataset A")}</label>
              <Select value={datasetA} onValueChange={setDatasetA}>
                <SelectTrigger><SelectValue placeholder={ui("选择数据集 A…", "Select dataset A...")} /></SelectTrigger>
                <SelectContent>
                  {datasets.map(d => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <ArrowRight className="w-5 h-5 text-muted-foreground mt-5 flex-shrink-0" />
            <div className="flex-1 min-w-[200px]">
              <label className="text-xs text-muted-foreground mb-1 block">{ui("数据集 B", "Dataset B")}</label>
              <Select value={datasetB} onValueChange={setDatasetB}>
                <SelectTrigger><SelectValue placeholder={ui("选择数据集 B…", "Select dataset B...")} /></SelectTrigger>
                <SelectContent>
                  {datasets.map(d => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <Button onClick={runComparison} disabled={isLoading || !datasetA || !datasetB} className="mt-5 gap-2">
              {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <GitCompare className="w-4 h-4" />}
              {ui("开始对比", "Compare")}
            </Button>
          </div>
        </CardContent>
      </Card>

      {!statsA && !statsB && !isLoading && (
        <div className="flex flex-col items-center justify-center py-16 text-center">
          <GitCompare className="w-12 h-12 text-muted-foreground mb-4" />
          <p className="text-lg font-medium">{ui("请选择两个数据集进行对比", "Select two datasets to compare")}</p>
          <p className="text-sm text-muted-foreground mt-1">{ui("查看两个数据集在规模、类别、划分比例及标注密度上的差异", "View differences in size, classes, splits, and annotation density")}</p>
        </div>
      )}

      {statsA && statsB && (
        <>
          {/* Summary comparison */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">{ui("概览对比", "Summary Comparison")}</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border">
                      <th className="text-left py-2 text-muted-foreground font-medium">{ui("指标", "Metric")}</th>
                      <th className="text-right py-2 text-blue-500">{nameOf(datasetA)}</th>
                      <th className="text-right py-2 text-emerald-500">{nameOf(datasetB)}</th>
                      <th className="text-right py-2 text-muted-foreground">{ui("差异", "Delta")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/40">
                    {[
                      { label: ui("图像总数", "Total Images"), a: statsA.total_images, b: statsB.total_images },
                      { label: ui("标注总数", "Total Annotations"), a: statsA.total_annotations, b: statsB.total_annotations },
                      { label: ui("类别数量", "Num Classes"), a: Object.keys(statsA.class_distribution || {}).length, b: Object.keys(statsB.class_distribution || {}).length },
                      { label: ui("平均每图标注数", "Avg Ann / Image"), a: Math.round(statsA.avg_annotations_per_image * 100) / 100, b: Math.round(statsB.avg_annotations_per_image * 100) / 100 },
                    ].map(row => (
                      <tr key={row.label}>
                        <td className="py-2 font-medium">{row.label}</td>
                        <td className="text-right py-2">{row.a.toLocaleString()}</td>
                        <td className="text-right py-2">{row.b.toLocaleString()}</td>
                        <td className="text-right py-2"><DeltaBadge a={row.a} b={row.b} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          {/* Class distribution comparison */}
          {allClasses.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{ui("类别分布", "Class Distribution")}</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto max-h-96">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-border sticky top-0 bg-card">
                        <th className="text-left py-2 text-muted-foreground font-medium">{ui("类别", "Class")}</th>
                        <th className="text-right py-2 text-blue-500">{nameOf(datasetA)}</th>
                        <th className="text-right py-2 text-emerald-500">{nameOf(datasetB)}</th>
                        <th className="text-right py-2 text-muted-foreground">{ui("变化", "Change")}</th>
                        <th className="py-2">{ui("归属", "Presence")}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/40">
                      {allClasses.map(cls => {
                        const a = (statsA.class_distribution || {})[cls] || 0
                        const b = (statsB.class_distribution || {})[cls] || 0
                        const onlyA = a > 0 && b === 0
                        const onlyB = a === 0 && b > 0
                        return (
                          <tr key={cls} className={cn(onlyA && 'bg-blue-500/5', onlyB && 'bg-emerald-500/5')}>
                            <td className="py-1.5 font-medium">{cls}</td>
                            <td className={cn('text-right py-1.5', a === 0 && 'text-muted-foreground')}>{a.toLocaleString()}</td>
                            <td className={cn('text-right py-1.5', b === 0 && 'text-muted-foreground')}>{b.toLocaleString()}</td>
                            <td className="text-right py-1.5">
                              {a > 0 && b > 0 ? <DeltaBadge a={a} b={b} /> : null}
                            </td>
                            <td className="py-1.5 text-center">
                              {onlyA && <Badge variant="secondary" className="text-xs bg-blue-500/20 text-blue-600">{ui("仅 A 存在", "A only")}</Badge>}
                              {onlyB && <Badge variant="secondary" className="text-xs bg-emerald-500/20 text-emerald-600">{ui("仅 B 存在", "B only")}</Badge>}
                              {!onlyA && !onlyB && <span className="text-xs text-muted-foreground">{ui("共有", "both")}</span>}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Splits comparison */}
          {(statsA.splits || statsB.splits) && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{ui("数据集划分分布", "Split Distribution")}</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 gap-6">
                  {[
                    { label: nameOf(datasetA), splits: statsA.splits, total: statsA.total_images, color: 'bg-blue-500' },
                    { label: nameOf(datasetB), splits: statsB.splits, total: statsB.total_images, color: 'bg-emerald-500' },
                  ].map(({ label, splits, total, color }) => (
                    <div key={label}>
                      <p className="text-sm font-medium mb-3">{label}</p>
                      {splits && Object.keys(splits).length > 0 ? (
                        <div className="space-y-2">
                          {Object.entries(splits).map(([split, count]) => (
                            <div key={split}>
                              <div className="flex justify-between text-xs mb-1">
                                <span>
                                  {split === 'train' ? ui("训练集 (train)", "Training (train)") : split === 'val' ? ui("验证集 (val)", "Validation (val)") : split === 'test' ? ui("测试集 (test)", "Test (test)") : split}
                                </span>
                                <span className="text-muted-foreground">{count} ({total > 0 ? ((count / total) * 100).toFixed(1) : 0}%)</span>
                              </div>
                              <div className="h-2 bg-secondary rounded-full overflow-hidden">
                                <div className={cn('h-full rounded-full', color)} style={{ width: `${total > 0 ? (count / total) * 100 : 0}%` }} />
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-sm text-muted-foreground">{ui("未定义数据集划分", "No splits defined")}</p>
                      )}
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  )
}
