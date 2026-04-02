import os

def get_folder_size(folder_path):
    total_size = 0
    for dirpath, dirnames, filenames in os.walk(folder_path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            if os.path.isfile(fp):
                total_size += os.path.getsize(fp)
    return total_size

folder_path = "C:/Users/AARIN/OneDrive/Desktop/Jarvis"  # apna path daal
size_bytes = get_folder_size(folder_path)
size_mb = size_bytes / (1024 * 1024)
size_gb = size_bytes / (1024 * 1024 * 1024)

print(f"Folder size: {size_mb:.2f} MB ({size_gb:.4f} GB)")
