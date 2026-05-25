import sqlite3
from pathlib import Path

def main():
    # Scriptin bulunduğu klasördeki planlama.sqlite dosyasını hedefler
    db_path = Path(__file__).parent / "planlama.sqlite"
    prefix = "OrTools"

    if not db_path.exists():
        print(f"Veritabanı bulunamadı: {db_path}")
        return

    print(f"Veritabanı: {db_path}")
    
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        
        # OrTools içeren tabloları bul (SQLite LIKE case-insensitive çalışır)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?", (f"%{prefix}%",))
        tables = [row[0] for row in cur.fetchall()]

        if not tables:
            print(f"İçinde '{prefix}' geçen tablo bulunamadı.")
            return

        print(f"{len(tables)} adet tablonun içeriği temizleniyor...")
        for table in tables:
            cur.execute(f"DELETE FROM [{table}]")
            print(f"Temizlendi: {table}")
        
        conn.commit()
        print("Veritabanı sıkıştırılıyor (VACUUM)...")
        conn.execute("VACUUM")
        print("İşlem tamamlandı.")

if __name__ == "__main__":
    main()