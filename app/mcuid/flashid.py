"""フラッシュメモリのJEDEC ID"""
FLASH_MAKER = {0xEF: "Winbond", 0xC8: "GigaDevice", 0xC2: "Macronix", 0x9D: "ISSI", 0x85: "Puya", 0x68: "Boya",
               0x5E: "Zbit", 0x0B: "XTX", 0xA1: "Fudan (FMSH)", 0x1C: "EON", 0x20: "XMC または Micron/ST（IDが共通）"}


def jedec(maker, rest):
    name = FLASH_MAKER.get(maker)
    return f"0x{maker:02X} {rest}" + (f"（{name}）" if name else "（メーカー名は未登録）")
