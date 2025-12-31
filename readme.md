# Remote Dataset Processor (SSH-Based)

这是一个高效的远程数据集处理工具集，包含三个核心脚本，分别负责**下载**、**上传**和**远程处理**。

与传统的“下载-处理-上传”模式不同，本工具集的核心处理脚本采用**远程编排**模式：直接在服务器上执行解压和清洗操作，仅从本地上传轻量级的 JSON 标注文件。

## 脚本概览

| 脚本名 | 功能描述 | 适用场景 |
| :--- | :--- | :--- |
| **`download_zips.py`** | **批量下载**：根据本地 JSON 文件名，从 DataWeave 平台批量下载对应的 ZIP 数据包到本地。 | 当你需要先将数据从云平台拉取到本地硬盘时。 |
| **`upload_zips.py`** | **批量上传**：将本地的 ZIP 文件批量上传到远程服务器。 | 当数据在本地，需要传输到服务器进行处理时。 |
| **`process_zip.py`** | **远程处理**：SSH 连接服务器，自动解压 ZIP、上传匹配的 JSON、清洗数据并归档。 | 当 ZIP 包已经在服务器上，需要进行解压和格式化处理时。 |
| **`upload_jsons.py`** | **JSON 上传**：仅将本地 JSON 文件上传到服务器对应文件夹中。 | 当服务器已有解压后的数据，仅需补充或更新标注文件时。 |

---

## 1. 下载脚本 (`download_zips.py`)

根据本地的 JSON 文件列表，自动去 DataWeave 平台下载对应的 ZIP 包。

### 配置
修改脚本顶部的配置区域：
*   `JSON_DIR`: 本地 JSON 文件所在目录（用于获取文件名列表）。
*   `SAVE_DIR`: 下载文件的保存路径。
*   `AUTH_TOKEN`: DataWeave 的 Bearer Token (需抓包获取)。
*   `DATAWEAVE_PATH_TEMPLATE`: DataWeave 上的文件路径模板。

### 运行
```bash
python download_zips.py
```

---

## 2. 上传脚本 (`upload_zips.py`)

将本地文件夹中的 ZIP 包批量上传到远程服务器。

### 配置
*   `LOCAL_ZIP_DIR`: 本地 ZIP 文件目录。
*   `SERVER_IP` / `SERVER_USER`: 服务器连接信息。
*   `SERVER_TARGET_DIR`: 服务器上的目标存储路径。

### 运行
```bash
python upload_zips.py
```

---

## 3. 远程处理脚本 (`process_zip.py`)

**核心脚本**。它不传输 ZIP 文件，而是指挥服务器处理已有的 ZIP 文件。

### 核心优势
*   **极速处理**：避免了 GB 级 ZIP 文件的网络传输，所有重型 I/O 操作都在服务器本地完成。
*   **远程注入**：自动将处理逻辑（Worker Script）部署到服务器临时目录。
*   **智能同步**：自动匹配本地的 JSON 标注文件并上传到服务器对应位置。
*   **断点续传**：处理成功的 ZIP 文件会被重命名为 `processed_` 前缀。

### 工作流程
1.  **连接**：SSH 连接远程服务器。
2.  **扫描**：获取服务器上所有未处理的 ZIP 文件。
3.  **循环处理**：
    *   在本地查找对应的 JSON 文件。
    *   将 JSON 上传到服务器临时目录。
    *   发送指令触发服务器端的解压、清洗、移动操作。
    *   成功后，重命名服务器上的原始 ZIP 文件。

### 配置
*   `LOCAL_JSON_DIR`: 本地 JSON 文件夹路径。
*   `SERVER_ZIP_DIR`: 服务器上存放 ZIP 的目录。
*   `SERVER_OUTPUT_DIR`: 处理结果的输出目录。
*   `RENAME_JSON`: 是否将上传的 JSON 重命名为 `annotations.json` (True/False)。

### 运行
```bash
python process_zip.py
```

---

## 4. JSON 上传脚本 (`upload_jsons.py`)

将本地 JSON 文件上传到服务器上已存在的对应文件夹中。

### 配置
*   `LOCAL_JSON_DIR`: 本地 JSON 目录。
*   `SERVER_BASE_DIR`: 服务器上的基础数据目录。
*   `TARGET_SUBDIR_NAME`: 目标子目录名（留空则直接放在根目录）。

### 运行
```bash
python upload_jsons.py
```

---

## 环境要求

### 本地环境 (Local)
*   Python 3.6+
*   依赖库：
    ```bash
    pip install paramiko requests
    ```

### 远程服务器 (Remote)
*   Linux 系统
*   已安装 Python 3 (`python3` 命令可用)
*   SSH 服务开启

# 远程服务器上存放原始 ZIP 文件的目录
# 建议先将 NAS 上的文件复制到服务器本地硬盘以获得最佳性能
SERVER_ZIP_DIR = "/data01/seg_dataset/blind_zips"

# 远程服务器上处理结果的输出目录
SERVER_OUTPUT_DIR = "/data01/seg_dataset/blind_processed"
# ===========================================
```

## 运行方法

1.  确保远程服务器上有待处理的 ZIP 文件。
2.  确保本地有对应的 JSON 文件。
3.  运行脚本：
    ```bash
    python3 process_zip.py
    ```

## 数据白名单

脚本在服务器端清洗时，仅保留以下文件/文件夹：

1.  `annotations.json` (由上传的 JSON 重命名)
2.  `sample.json`
3.  `ins.json`
4.  `sensor_config_combined_latest.json`
5.  `combined_scales/`
6.  `camera_cam_3M_front/` ... (以及其他相机和点云文件夹)

## 常见问题

*   **Permission denied**: 确保 `SERVER_USER` 对 `SERVER_ZIP_DIR` 和 `SERVER_OUTPUT_DIR` 有读写权限。
*   **JSON not found**: 脚本支持精确匹配 (`name.json`) 和模糊匹配 (`name` in filename)。请检查本地 JSON 文件名。
*   **SSH 连接失败**: 建议配置 SSH Key 免密登录，或者确保网络通畅。
