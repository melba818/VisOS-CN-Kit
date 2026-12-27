> 旧版双仓库方案，仅用于已有原版 VisOS 的用户。新装请看 [整合版说明](../README.md)，无需对整合版本身注入插件。安装器位于本仓库根目录。

# 给已有的上游 VisOS 加插件

以下命令只针对另一份独立的上游 VisOS，已验证的基准提交是 aaa7c4e。请先保存自己的修改。若想直接使用整合版，按根目录说明执行即可。

## 旋转框编辑器（可选）

在套件目录执行以下命令。已在 VisOS 上游版本 aaa7c4e 和该版本的本地汉化界面验证。

```sh
python install_obb.py ../VisOS --check
python install_obb.py ../VisOS
```

安装器将编辑器复制到 VisOS 的 components/visos-obb，修改 components/annotation-view.tsx 并保存还原记录。遇到版本不一致或本地文件冲突会停止。开发模式刷新页面，生产模式需重新构建并重启前端。卸载用 `python install_obb.py ../VisOS --uninstall`，随后按同样方式刷新或构建。卸载不会撤回已保存的标注。

在「图像标注」选择 YOLO 数据集和类别，按字母 **O** 或点击 **旋转框**。在空白处拖出矩形，拖框内移动，拖白色方块调整大小，拖黄色圆点旋转。按住 Shift 以 15° 为步长旋转。按 Esc 取消当前操作，Ctrl+Z 撤销，Del 删除。已存在的四点矩形可以直接编辑。普通多边形保留原样。

编辑器沿用 VisOS 的自动保存设置，关闭后需手动保存。标签以类别编号和四组归一化顶点写入 YOLO 文本。VisOS 可能将这类数据集归为 segmentation，训练时请明确选择 OBB 模型并确认每行有 9 个字段。一个训练集内不要混用水平框、任意多边形和 OBB。此扩展仅负责标注编辑，不会修改训练任务或启动训练。

## 三步快速开始

### 1. 同时拉取原版 VisOS 与本套件

```bash
git clone https://github.com/Dan04ggg/VisOS.git
git clone https://github.com/melba818/VisOS-CN-Kit.git
```

### 2. 一键注入中文汉化组件（并可选安装 AI Agent Skill）

```bash
# 仅安装中文汉化插件（普通大显存电脑/GPU 服务器）
python VisOS-CN-Kit/install.py ./VisOS

# 如果本机是显存 <3.5GB 的轻薄本，可附加低显存保护
python VisOS-CN-Kit/install.py ./VisOS --low-vram-guard

# 同时把 AI 自动工作流 Skill 安装到 Claude Code / Codex / Antigravity
python VisOS-CN-Kit/install.py ./VisOS --install-skill all
```

> 随时可以干净卸载还原原版 VisOS：
> ```bash
> python VisOS-CN-Kit/install.py ./VisOS --uninstall
> ```

### 3. 启动 VisOS

```bash
cd VisOS
python run.py start
```

浏览器打开 `http://localhost:3000` 即自动进入中文界面（按 `Alt + L` 或点击右下角 **`中 / EN`** 随时切换语言）。

---
