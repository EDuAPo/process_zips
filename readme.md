项目概述 / Project Overview

本项目包含一个用于批量处理 ZIP 压缩包并上传到远程服务器的 Python 脚本。处理步骤包括解压、重命名特定 JSON 为 `annotations.json`、收集并保留指定的文件/文件夹、清理不需要的文件、重新打包以及通过 SSH 将结果上传并在服务器上解压。

This repository contains a Python script to batch-process ZIP archives: extract, normalize files and folders, remove unnecessary items, repack, upload to a remote server via SSH, and extract there.

主要功能 / Key Features

- 批量处理：自动扫描指定目录并逐个处理 ZIP 文件
- 智能重组：查找并收集必需文件/文件夹到以 ZIP 名命名的子目录
- 自动重命名：将找到的目标 JSON 重命名为 `annotations.json`
- 清理无关文件：移除非必需内容以减小上传体积
- 上传并解压：使用 SSH/SFTP 上传到远程服务器并在服务器上解压
- 可配置：本地目录、服务器地址、用户名和远程目录均可在脚本中配置

必需文件/文件夹列表 / Required files and folders

处理过程中脚本会尝试查找并保留下列项目（共 15 项）：

- `annotations.json` (如果找到其它命名的 JSON，会被重命名为此)
- `camera_cam_3M_front/`
- `camera_cam_3M_left/`
- `camera_cam_3M_right/`
- `camera_cam_3M_rear/`
- `camera_cam_8M_wa_front/`
- `combined_scales/`
- `ins.json`
- `iv_points_front_left/`
- `iv_points_front_mid/`
- `iv_points_front_right/`
- `iv_points_rear_left/`
- `iv_points_rear_right/`
- `sensor_config_combined_latest.json`

（注：脚本会保留这些项目并删除其它非必需文件/文件夹。）

环境要求 / Requirements

- Python 3.6+
- 依赖包：`paramiko`（用于 SSH/SFTP 上传）

安装依赖 / Install dependencies

建议使用虚拟环境，然后安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install paramiko
```

配置 / Configuration

在 `process_zip.py` 中修改下列配置变量为你的环境值：

- `LOCAL_DIR`：本地包含 ZIP 文件的目录
- `SERVER_IP`：远程服务器 IP
- `SERVER_USER`：远程服务器用户名
- `SERVER_DIR`：远程目标目录（脚本会将文件上传到此目录并在服务器上解压）

示例配置片段：

```python
LOCAL_DIR = "/media/zgw/WD/from_rere/1230_roadedge/"
SERVER_IP = "222.223.112.212"
SERVER_USER = "user"
SERVER_DIR = "/data01/seg_dataset/roadedge"
```

使用方法 / Usage

在终端运行脚本：

```bash
python3 process_zip.py
```

脚本会：

1. 扫描 `LOCAL_DIR` 下的所有 `.zip` 文件
2. 逐个处理：解压到临时目录、重命名目标 JSON 为 `annotations.json`、收集并移动必要文件到以 ZIP 名命名的子目录、删除无关文件、重新打包
3. 使用 SSH/SFTP 上传新的 ZIP 到 `SERVER_DIR`，并在服务器上解压后删除该 ZIP

安全与注意事项 / Security & Notes

- 脚本默认使用 SSH 密钥认证（请确保你的 SSH 私钥已配置在 `ssh-agent` 或默认 `~/.ssh` 路径）
- 上传前请务必检查 `LOCAL_DIR` 与 `SERVER_DIR` 设置，避免误覆盖远程数据
- 建议先在小批量文件上测试脚本，确认行为符合预期

常见问题 / Troubleshooting

- 如果连接失败：检查网络、`SERVER_IP`、`SERVER_USER`，并验证 SSH 密钥是否可用
- 如果缺少依赖：运行 `pip install paramiko`
- 日志/输出：脚本会在控制台打印处理进度，建议观察每个文件的处理结果以便发现问题

变更记录 / Changelog

- 优化说明文档，整理使用步骤与配置示例
