"""Write build/version_info.txt for PyInstaller (--version-file) from ezy.APP_VERSION,
so Windows shows the app's name and version in Task Manager, Properties and the firewall prompt."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ezy import APP_NAME, APP_VERSION

nums = [int(x) for x in (APP_VERSION.split(".") + ["0"] * 4)[:4]]
t = tuple(nums)
txt = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{APP_NAME}'),
      StringStruct('FileDescription', '{APP_NAME} - multi-connection downloader'),
      StringStruct('FileVersion', '{APP_VERSION}'),
      StringStruct('InternalName', 'EzyInternet'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'EzyInternet.exe'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{APP_VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
os.makedirs("build", exist_ok=True)
open(os.path.join("build", "version_info.txt"), "w", encoding="utf-8").write(txt)
print("build/version_info.txt", APP_VERSION)
