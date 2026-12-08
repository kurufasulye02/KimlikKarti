import sys
import os
from app import IzinKartiApp
import tkinter as tk

if __name__ == "__main__":
    root = tk.Tk()
    
    # İkonu pencereye ekle (Varsa)
    try:
        # PyInstaller ile paketlendiğinde yolu doğru bulmak için
        base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_path, "app_icon.ico")
        if os.path.exists(icon_path):
            root.iconbitmap(icon_path)
    except Exception:
        pass
        
    app = IzinKartiApp(root)
    root.mainloop()