'use client'

import { useUi } from '@/components/visos-zh/language'
import { useState, useEffect } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Layers,
  Trash2,
  GitMerge,
  Copy,
  Plus,
  AlertTriangle,
  CheckCircle,
  ArrowRight,
  Search,
  RefreshCw,
  Pencil,
  ImageMinus
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Dataset } from '@/app/page'

const EXPORT_FORMATS = [
  { id: 'yolo',           name: 'YOLO' },
  { id: 'coco',           name: 'COCO JSON' },
  { id: 'pascal-voc',     name: 'Pascal VOC' },
  { id: 'labelme',        name: 'LabelMe' },
  { id: 'tensorflow-csv', name: 'TensorFlow CSV' },
  { id: 'createml',       name: 'CreateML' },
]

const TAB_LABELS: Record<'extract' | 'delete' | 'merge' | 'rename' | 'add' | 'remove-unannotated', string> = {
  extract: '提取类别',
  delete: '删除类别',
  merge: '合并类别',
  rename: '重命名',
  add: '添加类别',
  'remove-unannotated': '移除未标注图像',
}

interface ClassManagementViewProps {
  selectedDataset: Dataset | null
  datasets: Dataset[]
  setDatasets: (datasets: Dataset[]) => void
  apiUrl: string
}

interface ClassInfo {
  name: string
  count: number
  selected: boolean
}

export function ClassManagementView({ 
  selectedDataset, 
  datasets,
  setDatasets,
  apiUrl 
}: ClassManagementViewProps) {
  const ui = useUi()
  const [classes, setClasses] = useState<ClassInfo[]>([])
  const [loading, setLoading] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [activeTab, setActiveTab] = useState<'extract' | 'delete' | 'merge' | 'add' | 'rename' | 'remove-unannotated'>('extract')
  const [newClassName, setNewClassName] = useState('')
  const [mergeTargetName, setMergeTargetName] = useState('')
  const [extractOutputName, setExtractOutputName] = useState('')
  const [extractOutputFormat, setExtractOutputFormat] = useState('')
  const [renameNewName, setRenameNewName] = useState('')
  const [message, setMessage] = useState<{ type: 'success' | 'error', text: string } | null>(null)
  const [unannotatedCount, setUnannotatedCount] = useState<{ total: number; unannotated: number; annotated: number } | null>(null)

  useEffect(() => {
    if (selectedDataset) {
      loadClasses()
      setExtractOutputName(`${selectedDataset.name}_extracted`)
      setExtractOutputFormat(selectedDataset.format || '')
    }
  }, [selectedDataset])

  useEffect(() => {
    if (activeTab === 'remove-unannotated' && selectedDataset) {
      fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/unannotated-count`)
        .then(r => r.json())
        .then(data => setUnannotatedCount(data))
        .catch(() => setUnannotatedCount(null))
    }
  }, [activeTab, selectedDataset?.id])

  const loadClasses = async () => {
    if (!selectedDataset) return
    setLoading(true)
    setMessage(null)
    try {
      const response = await fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/classes`)
      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `服务器返回状态码 ${response.status}`)
      }
      const data = await response.json()
      const classData: Record<string, number> = data.classes || {}

      if (Object.keys(classData).length === 0 && selectedDataset.classes?.length > 0) {
        // Backend returned empty dict but dataset has known classes — use them as fallback
        setClasses(selectedDataset.classes.map(name => ({ name, count: 0, selected: false })))
      } else {
        setClasses(
          Object.entries(classData).map(([name, count]) => ({
            name,
            count: count as number,
            selected: false,
          }))
        )
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : '未知错误'
      setMessage({ type: 'error', text: `加载类别失败：${msg}` })
      // Still show whatever the dataset metadata has so the panel is not blank
      if (selectedDataset.classes?.length > 0) {
        setClasses(selectedDataset.classes.map(name => ({ name, count: 0, selected: false })))
      }
    } finally {
      setLoading(false)
    }
  }

  const toggleClass = (className: string) => {
    setClasses(classes.map(c => 
      c.name === className ? { ...c, selected: !c.selected } : c
    ))
  }

  const selectAll = () => {
    setClasses(classes.map(c => ({ ...c, selected: true })))
  }

  const deselectAll = () => {
    setClasses(classes.map(c => ({ ...c, selected: false })))
  }

  const selectedClasses = classes.filter(c => c.selected)
  const filteredClasses = classes.filter(c => 
    c.name.toLowerCase().includes(searchQuery.toLowerCase())
  )

  const handleExtractClasses = async () => {
    if (!selectedDataset || selectedClasses.length === 0) return
    setLoading(true)
    setMessage(null)

    try {
      const response = await fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/extract-classes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset_id: selectedDataset.id,
          classes_to_extract: selectedClasses.map(c => c.name),
          output_name: extractOutputName || `${selectedDataset.name}_extracted`,
          output_format: extractOutputFormat || undefined
        })
      })

      if (response.ok) {
        const data = await response.json()
        if (data.new_dataset) {
          setDatasets([...datasets, data.new_dataset])
        }
        setMessage({
          type: 'success',
          text: `已提取 ${selectedClasses.length} 个类别到新数据集，共包含 ${data.extracted_images} 张图像`
        })
        deselectAll()
      } else {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || '提取类别失败')
      }
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : '提取类别失败' })
    }
    setLoading(false)
  }

  const handleRenameClass = async () => {
    if (!selectedDataset || selectedClasses.length !== 1 || !renameNewName.trim()) return
    setLoading(true)
    setMessage(null)

    try {
      const response = await fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/rename-class`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset_id: selectedDataset.id,
          old_name: selectedClasses[0].name,
          new_name: renameNewName.trim()
        })
      })

      if (response.ok) {
        const data = await response.json()
        if (data.updated_dataset) {
          setDatasets(datasets.map(d =>
            d.id === selectedDataset.id ? data.updated_dataset : d
          ))
        }
        setMessage({
          type: 'success',
          text: `已将 "${selectedClasses[0].name}" 重命名为 "${renameNewName}"（共更新 ${data.renamed_annotations} 条标注）`
        })
        setRenameNewName('')
        deselectAll()
        loadClasses()
      } else {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || '重命名类别失败')
      }
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : '重命名类别失败' })
    }
    setLoading(false)
  }

  const handleDeleteClasses = async () => {
    if (!selectedDataset || selectedClasses.length === 0) return
    
    if (!confirm(`确定要删除选中的 ${selectedClasses.length} 个类别吗？此操作无法撤销。`)) {
      return
    }

    setLoading(true)
    setMessage(null)

    try {
      const response = await fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/delete-classes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset_id: selectedDataset.id,
          classes_to_delete: selectedClasses.map(c => c.name)
        })
      })

      if (response.ok) {
        const data = await response.json()
        if (data.updated_dataset) {
          setDatasets(datasets.map(d =>
            d.id === selectedDataset.id ? data.updated_dataset : d
          ))
        }
        setMessage({
          type: 'success',
          text: `已删除 ${selectedClasses.length} 个类别（共移除 ${data.deleted_annotations} 条标注）`
        })
        loadClasses()
      } else {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || '删除类别失败')
      }
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : '删除类别失败' })
    }
    setLoading(false)
  }

  const handleMergeClasses = async () => {
    if (!selectedDataset || selectedClasses.length < 2 || !mergeTargetName) return
    setLoading(true)
    setMessage(null)

    try {
      const response = await fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/merge-classes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset_id: selectedDataset.id,
          source_classes: selectedClasses.map(c => c.name),
          target_class: mergeTargetName
        })
      })

      if (response.ok) {
        const data = await response.json()
        if (data.updated_dataset) {
          setDatasets(datasets.map(d =>
            d.id === selectedDataset.id ? data.updated_dataset : d
          ))
        }
        setMessage({
          type: 'success',
          text: `已将 ${selectedClasses.length} 个类别合并为 "${mergeTargetName}"（共更新 ${data.merged_annotations} 条标注）`
        })
        setMergeTargetName('')
        loadClasses()
      } else {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || '合并类别失败')
      }
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : '合并类别失败' })
    }
    setLoading(false)
  }

  const handleAddClass = async () => {
    if (!selectedDataset || !newClassName.trim()) return
    setLoading(true)
    setMessage(null)

    try {
      const response = await fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/add-classes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset_id: selectedDataset.id,
          new_classes: [newClassName.trim()],
          use_model: false
        })
      })

      if (response.ok) {
        const data = await response.json()
        if (data.updated_dataset) {
          setDatasets(datasets.map(d => 
            d.id === selectedDataset.id ? data.updated_dataset : d
          ))
        }
        setMessage({ type: 'success', text: `已添加类别 "${newClassName}"` })
        setNewClassName('')
        loadClasses()
      } else {
        throw new Error('添加类别失败')
      }
    } catch (err) {
      setMessage({ type: 'error', text: '添加类别失败' })
    }
    setLoading(false)
  }

  const handleRemoveUnannotated = async () => {
    if (!selectedDataset) return
    setLoading(true)
    setMessage(null)
    try {
      const response = await fetch(`${apiUrl}/api/datasets/${selectedDataset.id}/remove-unannotated`, {
        method: 'POST',
      })
      if (response.ok) {
        const data = await response.json()
        if (data.updated_dataset) {
          setDatasets(datasets.map(d =>
            d.id === selectedDataset.id ? data.updated_dataset : d
          ))
        }
        const remaining = data.remaining ?? data.updated_dataset?.num_images ?? '?'
        setMessage({ type: 'success', text: `已移除 ${data.removed} 张未标注图像，剩余 ${remaining} 张图像。` })
        setUnannotatedCount(null)
        loadClasses()
      } else {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || '移除未标注图像失败')
      }
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : '移除未标注图像失败' })
    }
    setLoading(false)
  }

  if (!selectedDataset) {
    return (
      <div className="h-full flex flex-col items-center justify-center p-6 text-center">
        <div className="w-20 h-20 rounded-full bg-muted flex items-center justify-center mb-6">
          <Layers className="w-10 h-10 text-muted-foreground" />
        </div>
        <h2 className="text-2xl font-semibold text-foreground mb-2">{ui("未选择数据集", "No Dataset Selected")}</h2>
        <p className="text-muted-foreground max-w-md">
          {ui("请先选择一个数据集以管理其类别", "Select a dataset to manage its classes")}
        </p>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col p-6 overflow-y-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-semibold text-foreground">{ui("类别管理", "Class Management")}</h2>
          <p className="text-muted-foreground text-sm mt-1">
            {ui("在", "In")} {selectedDataset.name} {ui("中提取、删除、合并、重命名或添加类别", "extract, delete, merge, rename, or add classes")}
          </p>
        </div>
      </div>

      {message && (
        <div className={cn(
          'mb-4 p-3 rounded-lg flex items-center gap-2',
          message.type === 'success' ? 'bg-emerald-500/10 text-emerald-500 border border-emerald-500/20' : 'bg-destructive/10 text-destructive border border-destructive/20'
        )}>
          {message.type === 'success' ? <CheckCircle className="w-4 h-4" /> : <AlertTriangle className="w-4 h-4" />}
          <span className="text-sm">{message.text}</span>
          <button onClick={() => setMessage(null)} className="ml-auto text-xs underline">{ui("关闭", "Dismiss")}</button>
        </div>
      )}

      <div className="flex gap-6 flex-1 min-h-0">
        <Card className="w-80 flex-shrink-0 flex flex-col">
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <CardTitle className="text-base">{ui("类别列表 (", "Classes (")}{classes.length})</CardTitle>
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7"
                onClick={loadClasses}
                disabled={loading}
                title={ui("刷新类别列表", "Refresh class list")}
              >
                <RefreshCw className={cn("w-3.5 h-3.5", loading && "animate-spin")} />
              </Button>
            </div>
            <CardDescription>
              {ui("已选择", "Selected")} {selectedClasses.length} {ui("项", "items")}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 overflow-hidden flex flex-col">
            <div className="relative mb-3">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
              <Input 
                placeholder={ui("搜索类别…", "Search classes...")}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-9"
              />
            </div>
            
            <div className="flex items-center gap-2 mb-3">
              <Button variant="outline" size="sm" onClick={selectAll}>{ui("全选", "Select All")}</Button>
              <Button variant="outline" size="sm" onClick={deselectAll}>{ui("取消全选", "Deselect All")}</Button>
            </div>

            <div className="flex-1 overflow-y-auto space-y-1">
              {filteredClasses.map((cls) => (
                <div 
                  key={cls.name}
                  className={cn(
                    'flex items-center gap-3 p-2 rounded-lg cursor-pointer transition-colors',
                    cls.selected ? 'bg-primary/10' : 'hover:bg-muted'
                  )}
                  onClick={() => toggleClass(cls.name)}
                >
                  <Checkbox checked={cls.selected} />
                  <span className="flex-1 text-sm truncate">{cls.name}</span>
                  <span className="text-xs text-muted-foreground">{cls.count}</span>
                </div>
              ))}
              {filteredClasses.length === 0 && (
                <p className="text-sm text-muted-foreground text-center py-4">{ui("未找到匹配的类别", "No classes found")}</p>
              )}
            </div>
          </CardContent>
        </Card>

        <div className="flex-1 overflow-y-auto">
          <div className="flex flex-wrap gap-2 mb-4">
            {(['extract', 'delete', 'merge', 'rename', 'add', 'remove-unannotated'] as const).map((tab) => (
              <Button
                key={tab}
                variant={activeTab === tab ? 'default' : 'outline'}
                size="sm"
                onClick={() => setActiveTab(tab)}
              >
                {tab === 'extract' && <Copy className="w-4 h-4 mr-2" />}
                {tab === 'delete' && <Trash2 className="w-4 h-4 mr-2" />}
                {tab === 'merge' && <GitMerge className="w-4 h-4 mr-2" />}
                {tab === 'rename' && <Pencil className="w-4 h-4 mr-2" />}
                {tab === 'add' && <Plus className="w-4 h-4 mr-2" />}
                {tab === 'remove-unannotated' && <ImageMinus className="w-4 h-4 mr-2" />}
                {ui(TAB_LABELS[tab])}
              </Button>
            ))}
          </div>

          {activeTab === 'extract' && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <Copy className="w-5 h-5" />
                  {ui("提取类别为新数据集", "Extract Classes to New Dataset")}
                </CardTitle>
                <CardDescription>
                  {ui("创建一个仅包含所选类别的新数据集。仅保留至少包含一条所选类别标注的图像。", "Create a new dataset containing only the selected classes. Only images that have at least one annotation of those classes are included.")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label>{ui("输出数据集名称", "Output Dataset Name")}</Label>
                  <Input
                    value={extractOutputName}
                    onChange={(e) => setExtractOutputName(e.target.value)}
                    placeholder={ui("输入新数据集名称", "New dataset name")}
                  />
                </div>

                <div className="space-y-2">
                  <Label>{ui("输出格式", "Output Format")}</Label>
                  <select
                    className="w-full border rounded-md px-3 py-2 text-sm bg-background"
                    value={extractOutputFormat}
                    onChange={(e) => setExtractOutputFormat(e.target.value)}
                  >
                    {EXPORT_FORMATS.map(f => (
                      <option key={f.id} value={f.id}>{f.name}</option>
                    ))}
                  </select>
                  <p className="text-xs text-muted-foreground">
                    {ui("当前格式：", "Currently:")}{selectedDataset?.format || '—'}{ui("。修改此处可在提取时转换格式。", ". Change to convert the extracted dataset.")}
                  </p>
                </div>

                {selectedClasses.length > 0 && (
                  <div className="p-3 bg-muted rounded-lg">
                    <p className="text-sm font-medium mb-2">{ui("待提取类别：", "Classes to extract:")}</p>
                    <div className="flex flex-wrap gap-1">
                      {selectedClasses.map(c => (
                        <span key={c.name} className="px-2 py-0.5 bg-background rounded text-xs">
                          {c.name}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <Button
                  onClick={handleExtractClasses}
                  disabled={loading || selectedClasses.length === 0}
                  className="w-full"
                >
                  {loading ? ui("正在提取…", "Extracting...") : `提取选中的 ${selectedClasses.length} 个类别`}
                  <ArrowRight className="w-4 h-4 ml-2" />
                </Button>
              </CardContent>
            </Card>
          )}

          {activeTab === 'delete' && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <Trash2 className="w-5 h-5 text-destructive" />
                  {ui("删除类别", "Delete Classes")}
                </CardTitle>
                <CardDescription>
                  {ui("从数据集中移除所选类别及其对应标注", "Remove selected classes and their annotations from the dataset")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="p-4 bg-destructive/10 border border-destructive/20 rounded-lg">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="w-5 h-5 text-destructive flex-shrink-0 mt-0.5" />
                    <div>
                      <p className="font-medium text-destructive">{ui("警告", "Warning")}</p>
                      <p className="text-sm text-muted-foreground mt-1">
                        {ui("此操作将永久删除所选类别的全部标注。图像文件会保留，但其中属于这些类别的标签将被移除。", "This permanently removes annotations for the selected classes. Image files are kept.")}
                      </p>
                    </div>
                  </div>
                </div>

                {selectedClasses.length > 0 && (
                  <div className="p-3 bg-muted rounded-lg">
                    <p className="text-sm font-medium mb-2">{ui("待删除类别：", "Classes to delete:")}</p>
                    <div className="flex flex-wrap gap-1">
                      {selectedClasses.map(c => (
                        <span key={c.name} className="px-2 py-0.5 bg-destructive/20 text-destructive rounded text-xs">
                          {c.name}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <Button 
                  variant="destructive"
                  onClick={handleDeleteClasses} 
                  disabled={loading || selectedClasses.length === 0}
                  className="w-full"
                >
                  {loading ? ui("正在删除…", "Deleting...") : `删除选中的 ${selectedClasses.length} 个类别`}
                </Button>
              </CardContent>
            </Card>
          )}

          {activeTab === 'merge' && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <GitMerge className="w-5 h-5" />
                  {ui("合并类别", "Merge Classes")}
                </CardTitle>
                <CardDescription>
                  {ui("将多个类别合并为一个类别", "Combine multiple classes into a single class")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label>{ui("目标类别名称", "Target Class Name")}</Label>
                  <Input 
                    value={mergeTargetName}
                    onChange={(e) => setMergeTargetName(e.target.value)}
                    placeholder={ui("输入合并后的类别名称", "Name for merged class")}
                  />
                  <p className="text-xs text-muted-foreground">
                    {ui("所有选中的类别都将统一重命名为此类别", "All selected classes will be renamed to this class")}
                  </p>
                </div>

                {selectedClasses.length > 0 && (
                  <div className="p-3 bg-muted rounded-lg">
                    <p className="text-sm font-medium mb-2">{ui("待合并类别：", "Classes to merge:")}</p>
                    <div className="flex flex-wrap gap-1 items-center">
                      {selectedClasses.map((c, idx) => (
                        <span key={c.name}>
                          <span className="px-2 py-0.5 bg-background rounded text-xs">{c.name}</span>
                          {idx < selectedClasses.length - 1 && (
                            <span className="mx-1 text-muted-foreground">+</span>
                          )}
                        </span>
                      ))}
                      {mergeTargetName && (
                        <>
                          <ArrowRight className="w-4 h-4 mx-2 text-muted-foreground" />
                          <span className="px-2 py-0.5 bg-primary text-primary-foreground rounded text-xs">
                            {mergeTargetName}
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                )}

                <Button 
                  onClick={handleMergeClasses} 
                  disabled={loading || selectedClasses.length < 2 || !mergeTargetName}
                  className="w-full"
                >
                  {loading ? ui("正在合并…", "Merging...") : `合并选中的 ${selectedClasses.length} 个类别`}
                </Button>
                
                {selectedClasses.length < 2 && (
                  <p className="text-xs text-muted-foreground text-center">
                    {ui("请至少选择 2 个类别以进行合并", "Select at least 2 classes to merge")}
                  </p>
                )}
              </CardContent>
            </Card>
          )}

          {activeTab === 'rename' && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <Pencil className="w-5 h-5" />
                  {ui("重命名类别", "Rename Class")}
                </CardTitle>
                <CardDescription>
                  {ui("在数据集的所有标注中统一重命名某个类别", "Rename a class across all annotations in the dataset")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {selectedClasses.length === 1 ? (
                  <>
                    <div className="p-3 bg-muted rounded-lg">
                      <p className="text-sm text-muted-foreground mb-1">{ui("当前类别：", "Renaming class:")}</p>
                      <p className="font-medium">{selectedClasses[0].name}</p>
                      <p className="text-xs text-muted-foreground mt-1">{selectedClasses[0].count} {ui("条标注", "annotation(s)")}</p>
                    </div>
                    <div className="space-y-2">
                      <Label>{ui("新类别名称", "New Class Name")}</Label>
                      <Input
                        value={renameNewName}
                        onChange={(e) => setRenameNewName(e.target.value)}
                        placeholder={ui("输入新的类别名称", "Enter new name")}
                        onKeyDown={(e) => e.key === 'Enter' && handleRenameClass()}
                      />
                    </div>
                    {renameNewName && (
                      <div className="flex items-center gap-2 text-sm p-2 bg-muted rounded-lg">
                        <span className="px-2 py-0.5 bg-background rounded text-xs">{selectedClasses[0].name}</span>
                        <ArrowRight className="w-4 h-4 text-muted-foreground" />
                        <span className="px-2 py-0.5 bg-primary text-primary-foreground rounded text-xs">{renameNewName}</span>
                      </div>
                    )}
                    <Button
                      onClick={handleRenameClass}
                      disabled={loading || !renameNewName.trim() || renameNewName.trim() === selectedClasses[0].name}
                      className="w-full"
                    >
                      {loading ? ui("正在重命名…", "Renaming...") : ui("重命名类别", "Rename Class")}
                      <Pencil className="w-4 h-4 ml-2" />
                    </Button>
                  </>
                ) : (
                  <p className="text-sm text-muted-foreground text-center py-4">
                    {ui("请仅选择 1 个类别进行重命名", "Select exactly 1 class to rename")}
                  </p>
                )}
              </CardContent>
            </Card>
          )}

          {activeTab === 'add' && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <Plus className="w-5 h-5" />
                  {ui("添加新类别", "Add New Class")}
                </CardTitle>
                <CardDescription>
                  {ui("向数据集中添加新类别，以便后续手动标注", "Add a new class to the dataset for manual annotation")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label>{ui("类别名称", "Class Name")}</Label>
                  <Input
                    value={newClassName}
                    onChange={(e) => setNewClassName(e.target.value)}
                    placeholder={ui("输入新类别名称", "Enter new class name")}
                    onKeyDown={(e) => e.key === 'Enter' && handleAddClass()}
                  />
                </div>

                <Button
                  onClick={handleAddClass}
                  disabled={loading || !newClassName.trim()}
                  className="w-full"
                >
                  {loading ? ui("正在添加…", "Adding...") : ui("添加类别", "Add Class")}
                  <Plus className="w-4 h-4 ml-2" />
                </Button>
              </CardContent>
            </Card>
          )}

          {activeTab === 'remove-unannotated' && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <ImageMinus className="w-5 h-5 text-destructive" />
                  {ui("移除未标注图像", "Remove Unannotated Images")}
                </CardTitle>
                <CardDescription>
                  {ui("从此数据集中永久删除所有没有任何标注的图像", "Permanently delete all images that have no annotations from this dataset")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {unannotatedCount && (
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <div className="p-3 bg-muted rounded-lg">
                      <p className="text-2xl font-bold">{unannotatedCount.total}</p>
                      <p className="text-xs text-muted-foreground">{ui("图像总数", "Total images")}</p>
                    </div>
                    <div className="p-3 bg-destructive/10 rounded-lg">
                      <p className="text-2xl font-bold text-destructive">{unannotatedCount.unannotated}</p>
                      <p className="text-xs text-muted-foreground">{ui("将被移除", "Will be removed")}</p>
                    </div>
                    <div className="p-3 bg-emerald-500/10 rounded-lg">
                      <p className="text-2xl font-bold text-emerald-500">{unannotatedCount.annotated}</p>
                      <p className="text-xs text-muted-foreground">{ui("将保留", "Will remain")}</p>
                    </div>
                  </div>
                )}
                <div className="p-4 bg-destructive/10 border border-destructive/20 rounded-lg">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="w-5 h-5 text-destructive flex-shrink-0 mt-0.5" />
                    <div>
                      <p className="font-medium text-destructive">{ui("警告", "Warning")}</p>
                      <p className="text-sm text-muted-foreground mt-1">
                        {ui("此操作将永久删除所有零标注的图像文件，对应的标签文件也会一并移除，且无法撤销。", "All images without annotations and their label files will be deleted permanently. This cannot be undone.")}
                      </p>
                    </div>
                  </div>
                </div>
                <p className="text-sm text-muted-foreground">
                  {ui("适用于删除类别后清理数据集，或在训练前移除从未标注过的图像。", "Use after removing classes or to clean up unlabeled images before training.")}
                </p>
                <Button
                  variant="destructive"
                  onClick={handleRemoveUnannotated}
                  disabled={loading || (unannotatedCount?.unannotated === 0)}
                  className="w-full"
                >
                  {loading ? ui("正在移除…", "Removing...") : unannotatedCount?.unannotated === 0 ? ui("暂无未标注图像", "No unannotated images") : `移除 ${unannotatedCount?.unannotated ?? ''} 张未标注图像`}
                  <ImageMinus className="w-4 h-4 ml-2" />
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
