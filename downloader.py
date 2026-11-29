import os
import urllib.request
from pathlib import Path

# پوشه ذخیره
download_dir = Path("whl_packages")
download_dir.mkdir(exist_ok=True)

# لیست فایل‌های مورد نیاز
packages = {
    "pyaudio": "https://www.lfd.uci.edu/~gohlke/pythonlibs/bc3l4f4x/PyAudio-0.2.11-cp310-cp310-win_amd64.whl",
    "vosk": "https://github.com/alphacep/vosk-api/releases/download/v0.3.45/vosk-0.3.45-py3-none-win_amd64.whl",
    "opencv": "https://github.com/opencv/opencv-python/releases/download/4.9.0.80/opencv_python-4.9.0.80-cp37-abi3-win_amd64.whl",
    "pygame": "https://github.com/pygame/pygame/releases/download/2.6.0/pygame-2.6.0-cp310-cp310-win_amd64.whl",
    "pynput": "https://github.com/moses-palmer/pynput/releases/download/v1.7.7/pynput-1.7.7-py3-none-any.whl"
}

def download_file(url, filename):
    print(f"Downloading {filename}...")
    try:
        urllib.request.urlretrieve(url, filename)
        print(f"✅ Downloaded {filename}")
        return True
    except Exception as e:
        print(f"❌ Failed to download {filename}: {e}")
        return False

def main():
    print("Starting download of required packages...")
    
    for name, url in packages.items():
        filename = download_dir / f"{name}.whl"
        
        # استخراج نام اصلی فایل از URL
        original_filename = url.split("/")[-1]
        final_path = download_dir / original_filename
        
        if download_file(url, final_path):
            print(f"  Saved to: {final_path}")
    
    # ایجاد فایل bat برای نصب خودکار
    install_script = download_dir / "install_all.bat"
    with open(install_script, "w") as f:
        f.write("@echo off\n")
        f.write("echo Installing packages...\n\n")
        
        for whl_file in download_dir.glob("*.whl"):
            f.write(f"pip install {whl_file}\n")
        
        f.write("\necho Installing remaining packages from PyPI...\n")
        f.write("pip install pyautogui pyperclip psutil screen-brightness-control requests python-dotenv pywin32 edge-tts plyer SpeechRecognition\n")
        f.write("\necho Done!\npause\n")
    
    print(f"\n✅ All packages downloaded to {download_dir}")
    print(f"📦 Run {install_script} as administrator to install all packages")

if __name__ == "__main__":
    main()