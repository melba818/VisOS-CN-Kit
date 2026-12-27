'use client'

import { useUi } from '@/components/visos-zh/language'
import { useEffect } from 'react'
import { cn } from '@/lib/utils'
import { VisosLogo } from "@/components/ui/visos-logo"
import {
  Settings,
  Database,
  BarChart3,
  Images,
  ArrowUpDown,
  Copy,
  PenTool,
  Tag,
  Sparkles,
  Film,
  Scissors,
  ArrowLeftRight,
  GitMerge,
  FileCode,
  Cpu,
  Bot,
  List,
  Activity,
  BarChart2,
  Archive,
  ScanSearch,
  FlaskConical,
  X,
  type LucideIcon,
} from 'lucide-react'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { ViewType, Dataset } from '@/app/page'

interface SidebarProps {
  activeView: ViewType
  setActiveView: (view: ViewType) => void
  selectedDataset: Dataset | null
  isOpen?: boolean
  onClose?: () => void
}

interface NavItem {
  id: ViewType
  label: string
  icon: LucideIcon
  description: string
}

interface NavGroup {
  label: string
  items: NavItem[]
}

const navGroups: NavGroup[] = [
  {
    label: '数据管理',
    items: [
      {
        id: 'datasets',
        label: '数据集',
        icon: Database,
        description: '加载与管理图片数据集，支持上传 ZIP 压缩包或直接加载本地目录。',
      },
      {
        id: 'dashboard',
        label: '数据总览',
        icon: BarChart3,
        description: '查看当前数据集的统计概览、类别分布与标注进度。',
      },
      {
        id: 'gallery',
        label: '图库浏览',
        icon: Images,
        description: '以网格浏览全部图片与标注框，点击任意图片即可进入标注界面。',
      },
      {
        id: 'sorting',
        label: '筛选整理',
        icon: ArrowUpDown,
        description: '使用方向键逐张快速审核图片，一键保留或标记删除废片。',
      },
      {
        id: 'duplicate-detection',
        label: '重复检测',
        icon: Copy,
        description: '自动检测并清理数据集中完全重复或高度相似的图片（MD5 / pHash / CLIP）。',
      },
    ],
  },
  {
    label: '图像标注',
    items: [
      {
        id: 'annotate',
        label: '图像标注',
        icon: PenTool,
        description: '手动绘制边界框/多边形/关键点，或调用 AI 模型自动预标注后人工补标。',
      },
      {
        id: 'classes',
        label: '类别管理',
        icon: Tag,
        description: '新增、重命名、合并或提取目标检测类别（如 car、sheep、person）。',
      },
    ],
  },
  {
    label: '数据处理',
    items: [
      {
        id: 'split',
        label: '数据集切分',
        icon: Scissors,
        description: '按比例将数据集切分为训练集（Train）、验证集（Val）与测试集（Test）。',
      },
      {
        id: 'augmentation',
        label: '数据增强',
        icon: Sparkles,
        description: '通过翻转、旋转、色彩抖动、马赛克等变换自动扩充训练样本。',
      },
      {
        id: 'video-extraction',
        label: '视频抽帧',
        icon: Film,
        description: '从航拍或本地视频按帧间隔、均匀采样或场景变化抽取图片数据集。',
      },
      {
        id: 'convert',
        label: '格式转换',
        icon: ArrowLeftRight,
        description: '在 YOLO、COCO、Pascal VOC、LabelMe、DOTA 等多种标注格式间互转。',
      },
      {
        id: 'merge',
        label: '数据集合并',
        icon: GitMerge,
        description: '将多个独立数据集合并为一个统一数据集，并可视化映射重名类别。',
      },
      {
        id: 'yaml-wizard',
        label: 'YAML 配置',
        icon: FileCode,
        description: '可视化生成与编辑模型训练所需的 data.yaml 配置文件。',
      },
    ],
  },
  {
    label: '训练与推理',
    items: [
      {
        id: 'training',
        label: '模型训练',
        icon: Cpu,
        description: '在本地训练 YOLO / RT-DETR 等视觉模型，实时查看 Loss、mAP 与显存占用。',
      },
      {
        id: 'inference',
        label: '模型推理',
        icon: ScanSearch,
        description: '在图片、视频或摄像头画面上运行模型推理与多目标跟踪（ByteTrack 等）。',
      },
      {
        id: 'evaluate',
        label: '模型评测',
        icon: FlaskConical,
        description: '多模型同场 PK 评测，直观对比 mAP、精确率、召回率、延迟与 FPS。',
      },
      {
        id: 'models',
        label: '模型管理',
        icon: Bot,
        description: '下载预训练权重或导入自定义权重，按需加载与卸载显存。',
      },
      {
        id: 'batch-jobs',
        label: '批量任务',
        icon: List,
        description: '查看、监控与断点续跑后台自动预标注等耗时批处理任务。',
      },
    ],
  },
  {
    label: '质量分析',
    items: [
      {
        id: 'health',
        label: '数据体检',
        icon: Activity,
        description: '扫描数据集中的空标注、损坏图像、极端宽高比和类别不平衡问题。',
      },
      {
        id: 'compare',
        label: '数据集对比',
        icon: BarChart2,
        description: '并排对比多个数据集的样本量、类别分布与标注密度差异。',
      },
      {
        id: 'snapshots',
        label: '版本快照',
        icon: Archive,
        description: '在批量修改前保存数据集快照，随时一键回滚恢复。',
      },
    ],
  },
]

export function Sidebar({ activeView, setActiveView, selectedDataset, isOpen = false, onClose }: SidebarProps) {
  const ui = useUi()
  // Close sidebar on Escape key on mobile
  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose?.() }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [onClose])

  const handleNavigate = (view: ViewType) => {
    setActiveView(view)
    onClose?.()
  }

  return (
    <>
      {/* Mobile backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 md:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside className={cn(
        'relative flex flex-col bg-sidebar border-r border-sidebar-border overflow-hidden select-none shrink-0',
        // Desktop: always visible, fixed width
        'md:w-56 md:h-full md:static md:translate-x-0 md:z-auto',
        // Mobile: overlay slide-in
        'max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:w-72 max-md:z-50 max-md:h-full max-md:transition-transform max-md:duration-300',
        isOpen ? 'max-md:translate-x-0' : 'max-md:-translate-x-full',
      )}>

      {/* Ambient glow */}
      <div className="ambient-orb w-48 h-48 bg-primary -top-16 -left-16 absolute" />

      {/* Brand */}
      <div className="relative px-5 pt-5 pb-4 flex items-center justify-between">
        <VisosLogo size={100} showText={true} />
        {/* Mobile close button */}
        <button
          className="md:hidden p-1.5 rounded-lg text-sidebar-foreground/60 hover:text-sidebar-foreground hover:bg-sidebar-accent transition-colors"
          onClick={onClose}
          aria-label={ui("关闭菜单", "Close menu")}
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Active dataset pill */}
      {selectedDataset && (
        <div className="mx-3 mb-3 px-3 py-2.5 rounded-xl border border-primary/20 bg-primary/8 relative overflow-hidden">
          <div className="absolute inset-0 bg-gradient-to-br from-primary/10 to-transparent pointer-events-none" />
          <p className="text-[9px] font-mono uppercase tracking-[0.18em] text-primary/60 mb-1">
            {ui("当前数据集", "Active Dataset")}
          </p>
          <p className="text-xs font-semibold text-sidebar-foreground truncate leading-tight">
            {selectedDataset.name}
          </p>
          <div className="flex items-center gap-2 mt-1.5">
            <span className="text-[9px] px-1.5 py-0.5 bg-primary/15 text-primary rounded-md font-mono tracking-wider border border-primary/20">
              {selectedDataset.format?.toUpperCase()}
            </span>
            <span className="text-[9px] font-mono text-muted-foreground">
              {selectedDataset.num_images?.toLocaleString()} {ui("张图片", "images")}
            </span>
          </div>
        </div>
      )}

      {/* Divider */}
      <div className="h-px mx-3 bg-sidebar-border mb-2" />

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-2 pb-2 space-y-4">
        {navGroups.map((group) => (
          <div key={group.label}>
            <p className="px-2 mb-1 text-[9px] font-mono font-semibold uppercase tracking-[0.2em] text-muted-foreground/35 select-none">
              {ui(group.label)}
            </p>
            <div className="space-y-px">
              {group.items.map((item) => {
                const isActive = activeView === item.id
                const Icon = item.icon
                return (
                  <Tooltip key={item.id} delayDuration={700}>
                    <TooltipTrigger asChild>
                      <button
                        onClick={() => handleNavigate(item.id)}
                        className={cn(
                          'group relative w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-left',
                          'transition-all duration-150',
                          isActive
                            ? 'bg-primary/10 text-primary'
                            : 'text-sidebar-foreground/55 hover:text-sidebar-foreground hover:bg-sidebar-accent'
                        )}
                      >
                        {isActive && (
                          <span className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-4 bg-primary rounded-r-full" />
                        )}
                        <Icon
                          className={cn(
                            'w-3.5 h-3.5 shrink-0 transition-colors',
                            isActive
                              ? 'text-primary'
                              : 'text-muted-foreground/50 group-hover:text-sidebar-foreground/70'
                          )}
                          strokeWidth={1.75}
                        />
                        <span className={cn(
                          'text-[12px] leading-none transition-colors',
                          isActive ? 'font-semibold' : 'font-medium'
                        )}>
                          {ui(item.label)}
                        </span>
                      </button>
                    </TooltipTrigger>
                    <TooltipContent side="right" sideOffset={10} className="max-w-[210px] py-2.5 px-3">
                      <p className="font-semibold text-[11px] mb-0.5">{ui(item.label)}</p>
                      <p className="text-[11px] text-background/65 leading-snug">{ui(item.description)}</p>
                    </TooltipContent>
                  </Tooltip>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      <a href="https://github.com/melba818/VisOS-CN-Kit" target="_blank" rel="noopener noreferrer"
         className="block px-5 py-2 text-[11px] text-muted-foreground hover:text-primary">
        VisOS-CN-Kit · {ui("源代码", "Source")}
      </a>

      {/* Footer — Settings */}
      <div className="px-2 py-2 border-t border-sidebar-border">
        <Tooltip delayDuration={700}>
          <TooltipTrigger asChild>
            <button
              onClick={() => handleNavigate('settings')}
              className={cn(
                'group relative w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-left',
                'transition-all duration-150',
                activeView === 'settings'
                  ? 'bg-primary/10 text-primary'
                  : 'text-sidebar-foreground/55 hover:text-sidebar-foreground hover:bg-sidebar-accent'
              )}
            >
              {activeView === 'settings' && (
                <span className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-4 bg-primary rounded-r-full" />
              )}
              <Settings
                className={cn(
                  'w-3.5 h-3.5 shrink-0',
                  activeView === 'settings'
                    ? 'text-primary'
                    : 'text-muted-foreground/50 group-hover:text-sidebar-foreground/70'
                )}
                strokeWidth={1.75}
              />
              <span className={cn(
                'text-[12px] leading-none',
                activeView === 'settings' ? 'font-semibold' : 'font-medium'
              )}>
                {ui("系统设置", "Settings")}
              </span>
            </button>
          </TooltipTrigger>
          <TooltipContent side="right" sideOffset={10} className="max-w-[210px] py-2.5 px-3">
            <p className="font-semibold text-[11px] mb-0.5">{ui("系统设置", "Settings")}</p>
            <p className="text-[11px] text-background/65 leading-snug">{ui("配置后端 API 地址、数据与模型路径、GPU 设备和深浅色主题。", "Configure API connection, file paths, GPU device, and appearance.")}</p>
          </TooltipContent>
        </Tooltip>
      </div>
    </aside>
    </>
  )
}
