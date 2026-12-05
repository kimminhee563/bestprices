"""누가누가저렴한가 실행 파일.

    python main.py                      # data/synthetic_listings_3000.csv 사용
    python main.py data/내가모은데이터.csv  # 다른 CSV로 실행
"""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from core.data_loader import load_listings
from core.tag_search import TagSearchEngine
from gui.main_window import MainWindow

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA = BASE_DIR / "data" / "synthetic_listings_3000.csv"


def enable_high_dpi() -> None:
    """윈도우 화면 배율(125%·150%)에서 글자가 흐릿하게 보이지 않게 한다."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def main() -> None:
    data_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DATA
    enable_high_dpi()
    root = tk.Tk()
    try:
        listings = load_listings(data_path)
    except (OSError, ValueError) as error:
        root.withdraw()
        messagebox.showerror("데이터를 읽을 수 없어요", f"{data_path}\n\n{error}")
        return
    MainWindow(root, TagSearchEngine(listings), data_path)
    root.mainloop()


if __name__ == "__main__":
    main()
