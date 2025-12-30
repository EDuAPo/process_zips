import os
import zipfile
import re
import shutil
import paramiko
import tempfile
from pathlib import Path
import logging
from typing import Optional, Tuple, List, Dict
import psutil  # 需要安装：pip install psutil

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

class ZipProcessor:
    def __init__(self, local_dir: str, json_dir: str, server_ip: str, server_user: str, 
                 server_dir: str, temp_dir: str = None):
        """
        初始化处理器
        
        Args:
            local_dir: 本地ZIP文件目录
            json_dir: JSON文件目录（存放与ZIP同名的JSON文件）
            server_ip: 服务器IP
            server_user: 服务器用户名
            server_dir: 服务器目标目录
            temp_dir: 临时目录路径（可选，用于指定有足够空间的位置）
        """
        self.local_dir = Path(local_dir)
        self.json_dir = Path(json_dir)
        self.server_ip = server_ip
        self.server_user = server_user
        self.server_dir = Path(server_dir)
        
        # 设置临时目录
        if temp_dir:
            self.temp_dir = Path(temp_dir)
            self.temp_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"使用指定的临时目录: {self.temp_dir}")
        else:
            # 使用有足够空间的分区作为临时目录
            self.temp_dir = self._find_large_temp_dir()
            logger.info(f"使用自动选择的临时目录: {self.temp_dir}")
        
        # 验证本地目录
        if not self.local_dir.exists():
            raise ValueError(f"本地目录不存在: {local_dir}")
        if not self.local_dir.is_dir():
            raise ValueError(f"本地路径不是目录: {local_dir}")
        
        # 验证JSON目录
        if not self.json_dir.exists():
            raise ValueError(f"JSON目录不存在: {json_dir}")
        if not self.json_dir.is_dir():
            raise ValueError(f"JSON路径不是目录: {json_dir}")
        
        # 检查临时目录空间
        self._check_temp_space()
    
    def _find_large_temp_dir(self) -> Path:
        """查找有足够空间的临时目录"""
        # 尝试几个可能有足够空间的位置
        possible_dirs = [
            "/media/zgw/WD/temp",  # WD硬盘上的临时目录
            "/tmp",
            "/var/tmp",
            "/home/zgw/temp",
            str(self.local_dir.parent / "temp"),  # ZIP文件目录的父目录下的temp
        ]
        
        for dir_path in possible_dirs:
            try:
                path = Path(dir_path)
                path.mkdir(parents=True, exist_ok=True)
                
                # 检查该目录所在分区的可用空间
                usage = psutil.disk_usage(str(path))
                free_gb = usage.free / (1024**3)  # 转换为GB
                
                if free_gb > 50:  # 至少需要50GB空间
                    logger.info(f"找到可用空间充足的目录: {dir_path} (可用空间: {free_gb:.1f} GB)")
                    return path
                else:
                    logger.info(f"目录 {dir_path} 空间不足 (可用空间: {free_gb:.1f} GB)")
            except Exception as e:
                logger.debug(f"无法使用目录 {dir_path}: {str(e)}")
                continue
        
        # 如果都没找到，使用系统临时目录
        return Path(tempfile.gettempdir())
    
    def _check_temp_space(self):
        """检查临时目录空间"""
        try:
            usage = psutil.disk_usage(str(self.temp_dir))
            free_gb = usage.free / (1024**3)
            logger.info(f"临时目录可用空间: {free_gb:.1f} GB")
            
            if free_gb < 20:
                logger.warning(f"临时目录空间可能不足 (可用空间: {free_gb:.1f} GB)")
        except Exception as e:
            logger.warning(f"无法检查临时目录空间: {str(e)}")
    
    def find_external_json(self, zip_stem: str) -> Optional[Path]:
        """
        从外部JSON目录查找与ZIP同名的JSON文件
        
        Args:
            zip_stem: ZIP文件名（不含扩展名）
            
        Returns:
            找到的JSON文件路径，如果未找到则返回None
        """
        # 尝试多种可能的JSON文件名
        possible_names = [
            f"{zip_stem}.json",           # 完全匹配
        ]
        
        for json_name in possible_names:
            json_path = self.json_dir / json_name
            if json_path.exists():
                logger.info(f"找到外部JSON文件: {json_name}")
                return json_path
        
        # 如果找不到完全匹配的，尝试查找包含ZIP文件名的JSON文件
        logger.info(f"正在搜索包含 {zip_stem} 的JSON文件...")
        for json_file in self.json_dir.glob("*.json"):
            if zip_stem in json_file.stem:
                logger.info(f"找到匹配的JSON文件: {json_file.name}")
                return json_file
        
        # 列出JSON目录中的文件以帮助调试
        json_files = list(self.json_dir.glob("*.json"))
        if json_files:
            logger.warning(f"JSON目录中的文件: {[f.name for f in json_files[:5]]}")
        
        return None
    
    def find_common_directory_for_all_items(self, extract_dir: Path) -> Optional[Path]:
        """
        找到包含其他14个必需文件的目录（同一层）
        
        Args:
            extract_dir: 解压目录
            
        Returns:
            包含其他14个必需文件的目录路径，如果未找到则返回None
        """
        # 其他14个必需项目（不包括annotations.json，但包括sample.json）
        other_required_items = [
            "camera_cam_3M_front",  # 文件夹
            "camera_cam_3M_left",   # 文件夹
            "camera_cam_3M_right",  # 文件夹
            "camera_cam_3M_rear",   # 文件夹
            "camera_cam_8M_wa_front",  # 文件夹
            "combined_scales",      # 文件夹
            "ins.json",             # 文件
            "iv_points_front_left",  # 文件夹
            "iv_points_front_mid",   # 文件夹
            "iv_points_front_right", # 文件夹
            "iv_points_rear_left",   # 文件夹
            "iv_points_rear_right",  # 文件夹
            "sensor_config_combined_latest.json",  # 文件
            "sample.json",           # 文件 - 现在也作为必需文件
        ]
        
        # 记录每个目录包含的其他14个项目的数量
        directory_counts = {}
        
        # 遍历所有目录，统计每个目录包含的其他14个项目的数量
        for root, dirs, files in os.walk(extract_dir):
            current_dir = Path(root)
            
            count = 0
            
            # 检查当前目录下的文件夹
            for dir_name in dirs:
                if dir_name in other_required_items:
                    count += 1
            
            # 检查当前目录下的文件
            for file_name in files:
                if file_name in other_required_items:
                    count += 1
            
            if count > 0:
                directory_counts[current_dir] = count
        
        if not directory_counts:
            logger.warning("未找到任何必需项目")
            return None
        
        # 找到包含最多项目的目录
        best_dir = max(directory_counts.items(), key=lambda x: x[1])[0]
        best_count = directory_counts[best_dir]
        
        logger.info(f"找到包含 {best_count}/14 个其他必需项目的目录: {best_dir.relative_to(extract_dir)}")
        
        return best_dir
    
    def collect_and_move_all_required_items(self, extract_dir: Path, common_dir: Path, subfolder_path: Path) -> int:
        """
        收集其他14个必需项目并移动到一级子目录
        
        Args:
            extract_dir: 解压目录
            common_dir: 包含大部分必需项目的目录
            subfolder_path: 目标一级子目录
            
        Returns:
            成功移动的项目数量
        """
        moved_count = 0
        
        # 其他14个必需项目（包括sample.json）
        other_required_items = [
            "camera_cam_3M_front",  # 文件夹
            "camera_cam_3M_left",   # 文件夹
            "camera_cam_3M_right",  # 文件夹
            "camera_cam_3M_rear",   # 文件夹
            "camera_cam_8M_wa_front",  # 文件夹
            "combined_scales",      # 文件夹
            "ins.json",             # 文件
            "iv_points_front_left",  # 文件夹
            "iv_points_front_mid",   # 文件夹
            "iv_points_front_right", # 文件夹
            "iv_points_rear_left",   # 文件夹
            "iv_points_rear_right",  # 文件夹
            "sensor_config_combined_latest.json",  # 文件
            "sample.json"           # 文件 - 必需文件
        ]
        
        # 确保目标目录存在
        subfolder_path.mkdir(parents=True, exist_ok=True)
        
        # 首先在共同目录中查找
        found_items = []
        for item_name in other_required_items:
            item_path = common_dir / item_name
            if item_path.exists():
                found_items.append((item_name, item_path))
        
        # 如果共同目录中没有全部找到，在整个解压目录中搜索
        if len(found_items) < len(other_required_items):
            missing_items = [item for item in other_required_items if item not in [name for name, _ in found_items]]
            logger.info(f"在共同目录中找到 {len(found_items)} 个项目，正在搜索缺失的项目...")
            
            for item_name in missing_items:
                # 在整个解压目录中搜索
                for root, dirs, files in os.walk(extract_dir):
                    current_dir = Path(root)
                    
                    # 检查文件夹
                    if item_name in dirs:
                        item_path = current_dir / item_name
                        if (item_name, item_path) not in found_items:
                            found_items.append((item_name, item_path))
                            break
                    
                    # 检查文件
                    if item_name in files:
                        item_path = current_dir / item_name
                        if (item_name, item_path) not in found_items:
                            found_items.append((item_name, item_path))
                            break
        
        # 移动找到的所有项目
        for item_name, source_path in found_items:
            target_path = subfolder_path / item_name
            
            try:
                # 如果目标已存在，先删除
                if target_path.exists():
                    if target_path.is_dir():
                        shutil.rmtree(target_path)
                    else:
                        target_path.unlink()
                
                # 移动项目
                shutil.move(str(source_path), str(target_path))
                logger.info(f"移动: {item_name}")
                moved_count += 1
            except Exception as e:
                logger.warning(f"移动 {item_name} 时出错: {str(e)}")
        
        return moved_count
    
    def cleanup_subfolder(self, subfolder_path: Path):
        """
        清理一级子目录，只保留15个必需文件/文件夹
        
        Args:
            subfolder_path: 一级子目录路径
        """
        # 必须保留的15个项目（包括sample.json）
        keep_items = [
            "annotations.json",                   # 从外部复制并重命名
            "camera_cam_3M_front",               # 文件夹
            "camera_cam_3M_left",                # 文件夹
            "camera_cam_3M_right",               # 文件夹
            "camera_cam_3M_rear",                # 文件夹
            "camera_cam_8M_wa_front",            # 文件夹
            "combined_scales",                   # 文件夹
            "ins.json",                          # 文件
            "iv_points_front_left",              # 文件夹
            "iv_points_front_mid",               # 文件夹
            "iv_points_front_right",             # 文件夹
            "iv_points_rear_left",               # 文件夹
            "iv_points_rear_right",              # 文件夹
            "sensor_config_combined_latest.json", # 文件
            "sample.json"                        # 文件 - 必需文件
        ]
        
        # 检查子目录中的项目
        items_to_remove = []
        for item in subfolder_path.iterdir():
            if item.name not in keep_items:
                items_to_remove.append(item)
        
        for item in items_to_remove:
            try:
                if item.is_dir():
                    shutil.rmtree(item)
                    logger.info(f"删除无关文件夹: {item.name}")
                else:
                    item.unlink()
                    logger.info(f"删除无关文件: {item.name}")
            except Exception as e:
                logger.warning(f"删除 {item.name} 时出错: {str(e)}")
        
        # 验证最终结果
        final_items = list(subfolder_path.iterdir())
        final_count = len(final_items)
        
        if final_count == 15:
            logger.info(f"✅ 一级子目录包含所有15个必需项目")
        elif final_count > 15:
            logger.warning(f"⚠️ 一级子目录包含 {final_count} 个项目，超过15个")
            # 列出多余的项目
            current_items = [item.name for item in final_items]
            extra_items = [item for item in current_items if item not in keep_items]
            logger.warning(f"多余的项目: {extra_items}")
        else:
            logger.warning(f"⚠️ 一级子目录只有 {final_count} 个项目，缺失 {15-final_count} 个项目")
            
            # 列出缺失的项目
            current_items = [item.name for item in final_items]
            missing_items = [item for item in keep_items if item not in current_items]
            logger.warning(f"缺失的项目: {missing_items}")
    
    def process_zip(self, zip_path: Path) -> Optional[Path]:
        """
        处理单个ZIP文件
        
        Args:
            zip_path: ZIP文件路径
            
        Returns:
            处理后新ZIP文件的路径，如果失败则返回None
        """
        logger.info(f"开始处理文件: {zip_path.name}")
        
        # 从ZIP文件名提取子文件夹名称（去掉扩展名）
        zip_stem = zip_path.stem
        
        # 在指定的临时目录中创建临时目录
        try:
            # 使用tempfile.TemporaryDirectory，但指定目录
            temp_dir = tempfile.mkdtemp(dir=str(self.temp_dir))
            temp_path = Path(temp_dir)
            logger.info(f"创建临时目录: {temp_path}")
        except Exception as e:
            logger.error(f"创建临时目录失败: {str(e)}")
            return None
        
        try:
            # 解压ZIP文件
            logger.info(f"解压文件...")
            
            # 检查ZIP文件大小
            zip_size_mb = zip_path.stat().st_size / (1024 * 1024)
            logger.info(f"ZIP文件大小: {zip_size_mb:.1f} MB")
            
            # 检查临时目录空间是否足够
            try:
                usage = psutil.disk_usage(str(self.temp_dir))
                free_gb = usage.free / (1024**3)
                required_gb = zip_size_mb / 1024 * 3  # 假设需要3倍空间用于解压和处理
                
                if free_gb < required_gb:
                    logger.error(f"临时目录空间不足。可用空间: {free_gb:.1f} GB，预计需要: {required_gb:.1f} GB")
                    return None
            except:
                pass  # 如果检查空间失败，继续处理
            
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_path)
            
            # 从外部JSON目录查找JSON文件
            logger.info(f"查找外部JSON文件...")
            external_json = self.find_external_json(zip_stem)
            if not external_json:
                logger.warning(f"未找到与 {zip_stem} 对应的JSON文件")
                # 清理临时目录
                shutil.rmtree(temp_path, ignore_errors=True)
                return None
            
            # 找到包含其他14个必需文件的目录
            logger.info("正在寻找必须文件（文件夹）...")
            common_dir = self.find_common_directory_for_all_items(temp_path)
            if not common_dir:
                logger.warning(f"未找到包含必需文件的目录")
                # 清理临时目录
                shutil.rmtree(temp_path, ignore_errors=True)
                return None
            
            # 创建一级子目录
            subfolder_path = temp_path / zip_stem
            subfolder_path.mkdir(parents=True, exist_ok=True)
            
            # 复制外部JSON文件到一级子目录并重命名
            annotations_path = subfolder_path / "annotations.json"
            try:
                shutil.copy2(str(external_json), str(annotations_path))
                logger.info(f"复制并重命名: {external_json.name} -> annotations.json")
            except Exception as e:
                logger.warning(f"复制JSON文件时出错: {str(e)}")
                # 清理临时目录
                shutil.rmtree(temp_path, ignore_errors=True)
                return None
            
            # 收集并移动其他14个必需项目到一级子目录
            moved_count = self.collect_and_move_all_required_items(temp_path, common_dir, subfolder_path)
            logger.info(f"已移动 {moved_count} 个项目到一级子目录")
            
            # 清理一级子目录，只保留15个必需项目
            logger.info("清理一级子目录...")
            self.cleanup_subfolder(subfolder_path)
            
            # 确保子目录不为空
            if not any(subfolder_path.iterdir()):
                logger.error(f"一级子目录为空，无法创建ZIP")
                # 清理临时目录
                shutil.rmtree(temp_path, ignore_errors=True)
                return None
            
            # 创建新的ZIP文件
            new_zip_path = zip_path.parent / f"processed_{zip_path.name}"
            logger.info(f"创建新ZIP文件...")
            
            with zipfile.ZipFile(new_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                # 将一级子目录内的所有项目添加到ZIP中
                for item_path in subfolder_path.rglob("*"):
                    if item_path.is_file():
                        # 计算在ZIP中的相对路径
                        arcname = item_path.relative_to(temp_path)
                        zipf.write(item_path, arcname)
            
            # 打印新ZIP文件大小
            file_size_mb = new_zip_path.stat().st_size / (1024 * 1024)
            logger.info(f"新ZIP文件大小: {file_size_mb:.1f} MB")
            
            # 清理临时目录
            logger.info(f"清理临时目录...")
            shutil.rmtree(temp_path, ignore_errors=True)
            
            return new_zip_path
            
        except Exception as e:
            logger.error(f"处理文件时出错: {str(e)}")
            # 清理临时目录
            try:
                shutil.rmtree(temp_path, ignore_errors=True)
            except:
                pass
            return None
    
    def connect_to_server(self) -> Optional[paramiko.SSHClient]:
        """
        连接到服务器
        
        Returns:
            SSH客户端对象，如果连接失败则返回None
        """
        try:
            # 创建SSH客户端
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            logger.info(f"连接到服务器: {self.server_user}@{self.server_ip}")
            
            # 使用默认的SSH密钥
            ssh.connect(
                hostname=self.server_ip,
                username=self.server_user,
                timeout=30
            )
            
            return ssh
            
        except Exception as e:
            logger.error(f"连接服务器失败: {str(e)}")
            return None
    
    def upload_and_process_on_server(self, ssh: paramiko.SSHClient, local_zip_path: Path) -> bool:
        """
        上传文件到服务器并处理
        
        Args:
            ssh: SSH客户端
            local_zip_path: 本地ZIP文件路径
            
        Returns:
            操作是否成功
        """
        try:
            # 创建SFTP客户端
            sftp = ssh.open_sftp()
            
            # 确保服务器目录存在
            stdin, stdout, stderr = ssh.exec_command(f"mkdir -p {self.server_dir}")
            stdout.channel.recv_exit_status()
            
            # 上传文件
            remote_path = self.server_dir / local_zip_path.name
            logger.info(f"上传文件到服务器...")
            
            # 获取文件大小
            file_size = local_zip_path.stat().st_size
            file_size_mb = file_size / (1024 * 1024)
            logger.info(f"文件大小: {file_size_mb:.1f} MB")
            
            # 设置上传进度回调
            last_percent = 0
            def upload_progress(transferred, total):
                nonlocal last_percent
                if total > 0:
                    percent = transferred / total * 100
                    if percent - last_percent >= 10 or percent == 100:
                        transferred_mb = transferred / (1024 * 1024)
                        total_mb = total / (1024 * 1024)
                        logger.info(f"上传进度: {percent:.0f}% ({transferred_mb:.1f}/{total_mb:.1f} MB)")
                        last_percent = percent
            
            sftp.put(str(local_zip_path), str(remote_path), callback=upload_progress)
            sftp.close()
            
            # 在服务器上解压文件
            logger.info(f"在服务器上解压文件...")
            unzip_cmd = f"unzip -o '{remote_path}' -d '{self.server_dir}'"
            stdin, stdout, stderr = ssh.exec_command(unzip_cmd)
            exit_status = stdout.channel.recv_exit_status()
            
            if exit_status != 0:
                error_msg = stderr.read().decode()
                logger.error(f"服务器解压失败: {error_msg}")
                return False
            
            # 删除服务器上的ZIP文件
            logger.info(f"删除服务器上的ZIP文件...")
            rm_cmd = f"rm -f '{remote_path}'"
            stdin, stdout, stderr = ssh.exec_command(rm_cmd)
            stdout.channel.recv_exit_status()
            
            return True
            
        except Exception as e:
            logger.error(f"服务器处理失败: {str(e)}")
            return False
    
    def process_all_zips(self):
        """处理所有ZIP文件"""
        # 查找所有ZIP文件
        zip_files = list(self.local_dir.glob("*.zip"))
        # 排除已处理的文件
        zip_files = [z for z in zip_files if not z.name.startswith("processed_")]
        
        if not zip_files:
            logger.warning(f"未找到ZIP文件")
            return
        
        logger.info(f"找到 {len(zip_files)} 个ZIP文件")
        
        # 连接到服务器
        ssh = self.connect_to_server()
        if not ssh:
            logger.error("无法连接到服务器，停止处理")
            return
        
        processed_count = 0
        failed_count = 0
        
        try:
            for zip_path in zip_files:
                logger.info(f"处理第 {processed_count + failed_count + 1}/{len(zip_files)} 个文件")
                
                # 处理ZIP文件
                processed_zip = self.process_zip(zip_path)
                
                if processed_zip:
                    # 上传到服务器并处理
                    if self.upload_and_process_on_server(ssh, processed_zip):
                        processed_count += 1
                        logger.info(f"文件处理成功: {zip_path.name}")
                    else:
                        failed_count += 1
                        logger.error(f"文件上传失败: {zip_path.name}")
                    
                    # 删除处理后的临时ZIP文件
                    try:
                        processed_zip.unlink()
                    except Exception:
                        pass
                else:
                    failed_count += 1
                    logger.error(f"文件处理失败: {zip_path.name}")
        
        finally:
            # 关闭SSH连接
            ssh.close()
        
        logger.info(f"处理完成！总计: {len(zip_files)}")
        logger.info(f"成功: {processed_count}, 失败: {failed_count}")


def main():
    """主函数"""
    # 配置参数
    LOCAL_DIR = "/media/zgw/WD/from_rere/1230frame/"           # 本地ZIP文件目录
    JSON_DIR = "/media/zgw/WD/from_rere/1230导出/拉框/"        # JSON文件目录
    SERVER_IP = "222.223.112.212"                             # 服务器IP地址
    SERVER_USER = "user"                                      # 服务器用户名
    SERVER_DIR = "/data01/dataset/scenesnew"                  # 服务器目标目录
    TEMP_DIR = "/media/zgw/WD/"                           # 临时目录，使用WD硬盘上的空间
    
    try:
        # 创建临时目录（如果不存在）
        temp_path = Path(TEMP_DIR)
        temp_path.mkdir(parents=True, exist_ok=True)
        
        # 创建处理器
        processor = ZipProcessor(
            local_dir=LOCAL_DIR,
            json_dir=JSON_DIR,
            server_ip=SERVER_IP,
            server_user=SERVER_USER,
            server_dir=SERVER_DIR,
            temp_dir=TEMP_DIR
        )
        
        # 处理所有ZIP文件
        processor.process_all_zips()
        
    except Exception as e:
        logger.error(f"处理过程中发生错误: {str(e)}")


if __name__ == "__main__":
    # 安装依赖：pip install psutil paramiko
    main()