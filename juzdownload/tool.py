import os
import shutil
import zipfile
from io import BytesIO
from typing import Optional


def delete_any(path):
    """
    通用删除方法：自动识别文件/空文件夹/非空文件夹，一键删除
    :param path: 要删除的路径（相对路径/绝对路径均可）
    """
    if os.path.exists(path):  # 先判断路径是否存在
        if os.path.isfile(path):
            os.remove(path)  # 删除文件
            return (f"文件 {path} 删除成功")
        else:
            shutil.rmtree(path)  # 删除文件夹（空/非空均可）
            return (f"文件夹 {path} 删除成功（含内部所有内容）")
    else:
        return (f"路径 {path} 不存在，无需删除")


def delete_files(file_list):
    """
    删除指定列表中的文件
    :param file_list: 包含文件路径/名称的列表
    """
    if not isinstance(file_list, list):
        print("错误：参数必须是列表类型")
        return

    for file_name in file_list:
        # 去除字符串两端空白，避免因空格导致路径错误
        file_name = file_name.strip()
        if not file_name:
            continue

        # 检查文件是否存在且是文件类型
        if os.path.exists(file_name):
            if os.path.isfile(file_name):
                try:
                    os.remove(file_name)
                    # print(f"成功删除文件：{file_name}")
                except Exception as e:
                    print(f"删除文件 {file_name} 失败：{str(e)}")
        #     else:
        #         print(f"{file_name} 不是文件，跳过删除")
        # else:
        #     print(f"文件 {file_name} 不存在，跳过删除")


def delete_directories(dir_list):
    """
    删除指定列表中的目录（空目录/非空目录均可）
    :param dir_list: 包含目录路径/名称的列表
    """
    if not isinstance(dir_list, list):
        # print("错误：参数必须是列表类型")
        return

    for dir_name in dir_list:
        # 去除字符串两端空白
        dir_name = dir_name.strip()
        if not dir_name:
            continue

        # 检查目录是否存在且是目录类型
        if os.path.exists(dir_name):
            if os.path.isdir(dir_name):
                try:
                    # shutil.rmtree 递归删除目录及所有内容，兼容空/非空目录
                    shutil.rmtree(dir_name)
                    # print(f"成功删除目录：{dir_name}")
                except Exception as e:
                    print(f"删除目录 {dir_name} 失败：{str(e)}")
        #     else:
        #         print(f"{dir_name} 不是目录，跳过删除")
        # else:
        #     print(f"目录 {dir_name} 不存在，跳过删除")


def pack_paths_to_bytes(paths: list) -> Optional[bytes]:
    """
    纯内存打包：列表传参，支持任意数量文件/文件夹混合，保留目录结构（兼容空目录）
    :param paths: 待打包的文件/文件夹路径列表，如 ["test.txt", "dir1", "dir2/sub_file.py"]
    :return: 打包后的二进制字节流（bytes），无有效内容返回None
    """
    # 校验入参是否为列表，避免传参错误
    if not isinstance(paths, list):
        print("❌ 入参错误，必须传入路径列表！")
        return None
    if not paths:
        print("❌ 路径列表为空，无内容可打包！")
        return None

    # 初始化内存字节流（替代本地zip文件，全程无磁盘IO）
    zip_buffer = BytesIO()
    # 创建zip对象，使用标准压缩模式（平衡压缩率和速度，跨平台兼容）
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        has_valid_content = False  # 标记是否有有效内容被打包

        # 遍历列表中所有路径
        for path in paths:
            # 统一转字符串，避免传入非字符串路径
            path = str(path)
            # 跳过不存在的路径
            if not os.path.exists(path):
                print(f"⚠️  路径不存在，已跳过：{path}")
                continue
            # 绝对路径（避免相对路径歧义，可选）
            abs_path = os.path.abspath(path)

            # 处理「文件」：直接添加到zip，保留文件名
            if os.path.isfile(abs_path):
                zip_relative_path = os.path.basename(abs_path)
                zip_file.write(abs_path, zip_relative_path)
                print(f"✅ 已添加文件：{path}")
                has_valid_content = True
            # 处理「文件夹」：兼容空目录和非空目录，保留完整目录结构
            elif os.path.isdir(abs_path):
                # 第一步：检查是否是空目录
                is_empty = True
                for _ in os.scandir(abs_path):
                    is_empty = False
                    break

                if is_empty:
                    # 空目录：手动添加目录项（结尾必须加/，否则会被识别为文件）
                    dir_relative_path = os.path.basename(abs_path) + "/"
                    # 创建ZipInfo对象来表示空目录
                    dir_info = zipfile.ZipInfo(dir_relative_path)
                    dir_info.external_attr = 0o40755 << 16  # 设置目录权限（unix风格）
                    zip_file.writestr(dir_info, "")  # 写入空目录
                    print(f"✅ 已添加空目录：{path}")
                    has_valid_content = True
                else:
                    # 非空目录：递归添加所有内容，保留「文件夹名+内部完整目录结构」
                    for root, _, files in os.walk(abs_path):
                        for file in files:
                            file_full_path = os.path.join(root, file)
                            # 计算zip内相对路径（核心：解包后还原原文件夹结构）
                            zip_relative_path = os.path.relpath(file_full_path, os.path.dirname(abs_path))
                            zip_file.write(file_full_path, zip_relative_path)
                    print(f"✅ 已添加文件夹（含所有子内容）：{path}")
                    has_valid_content = True
            # 非文件/文件夹（如设备文件），直接跳过
            else:
                print(f"⚠️  非有效文件/文件夹，已跳过：{path}")
                continue

    # 无有效内容则返回None，否则返回字节流
    if not has_valid_content:
        print("❌ 无有效文件/目录被打包，返回None！")
        return None
    # 将指针移到开头，确保读取到完整的字节流
    zip_buffer.seek(0)
    return zip_buffer.getvalue()


def unpack_bytes_to_paths(zip_bytes: bytes, save_dir: str = "unpacked") -> bool:
    """
    将打包的二进制字节流解包还原为文件/文件夹（传输后必备操作）
    :param zip_bytes: 打包后的二进制字节流（pack_paths_to_bytes的返回值）
    :param save_dir: 解包后的保存目录，默认创建「unpacked」文件夹
    :return: 解包成功返回True，失败返回False
    """
    if not isinstance(zip_bytes, bytes):
        print("❌ 入参错误，必须传入二进制字节流！")
        return False
    if not zip_bytes:
        print("❌ 二进制流为空，无法解包！")
        return False

    # 创建解包保存目录（已存在则不报错）
    os.makedirs(save_dir, exist_ok=True)
    print(f"📂 解包保存目录：{os.path.abspath(save_dir)}")

    try:
        # 将二进制流写入内存字节流，用于解包
        zip_buffer = BytesIO(zip_bytes)
        zip_buffer.seek(0)  # 指针移到开头
        # 读取内存zip包并解包
        with zipfile.ZipFile(zip_buffer, "r") as zip_file:
            zip_file.extractall(path=save_dir)  # 批量解包所有内容
        print("✅ 解包完成，已还原所有文件/文件夹！")
        return True
    except Exception as e:
        print(f"❌ 解包失败：{str(e)}")
        return False
