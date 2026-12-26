"""アプリに同梱するフォントを src/fonts/ に作る。

- MyLoot Sans: Noto Sans(欧文)。ウエイト400-600の可変フォント1ファイル
- MyLoot JP:   Noto Sans JP を横方向に縮めた長体版。同じく1ファイル

比率を変えるときは JP_SCALE を直して `python scripts/build-fonts.py` を実行する。
必要なもの: pip install fonttools brotli
元のフォントは初回だけ Google Fonts の公式リポジトリから取得する(アプリの実行時には取得しない)。
"""
import io
import shutil
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.otBase import BaseTable, ValueRecord
from fontTools.varLib import instancer

JP_SCALE = 0.9
WEIGHTS = (400, 400, 600)  # 最小, 既定, 最大

# 元フォントを固定するためのコミット
COMMIT = 'd50d12f162efc7bde4ce60f64b03949c56c9f317'
BASE = f'https://raw.githubusercontent.com/google/fonts/{COMMIT}/ofl'
SOURCES = {
    'NotoSans.ttf': f'{BASE}/notosans/NotoSans%5Bwdth,wght%5D.ttf',
    'NotoSansJP.ttf': f'{BASE}/notosansjp/NotoSansJP%5Bwght%5D.ttf',
    'OFL-MyLootSans.txt': f'{BASE}/notosans/OFL.txt',
    'OFL-MyLootJP.txt': f'{BASE}/notosansjp/OFL.txt',
}

# 欧文として残す範囲(ラテン、ギリシャ、キリル、ベトナム語、記号)
LATIN_RANGES = (
    '0000-036F,0370-03FF,0400-052F,1C80-1C8A,1D00-1DBF,1E00-1FFF,2000-206F,'
    '20A0-20C0,2113,2116,2122,2191,2193,2212,2215,2C60-2C7F,2DE0-2DFF,'
    'A640-A69F,A720-A7FF,FE2E-FE2F,FEFF,FFFD'
)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / 'node_modules/.cache/fonts'
OUT = ROOT / 'src/fonts'


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if not (CACHE / name).exists():
            print(f'download {name}')
            urllib.request.urlretrieve(url, CACHE / name)


def scale_positions(node, scale, seen):
    """GPOS(palt の詰め幅など)の横方向の値を同じ比率にする"""
    if isinstance(node, list):
        for child in node:
            scale_positions(child, scale, seen)
        return
    if id(node) in seen:
        return
    seen.add(id(node))
    if isinstance(node, ValueRecord):
        for key in ('XPlacement', 'XAdvance'):
            if hasattr(node, key):
                setattr(node, key, round(getattr(node, key) * scale))
    if isinstance(node, (BaseTable, ValueRecord)):
        if type(node).__name__ == 'Anchor':
            node.XCoordinate = round(node.XCoordinate * scale)
        for child in list(vars(node).values()):
            scale_positions(child, scale, seen)


def condense(font, scale):
    """可変フォントの字形、字幅、ウエイトごとの変化量を横方向に縮める"""
    glyf, hmtx = font['glyf'], font['hmtx']

    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if glyph.isComposite():
            for part in glyph.components:
                part.x = round(part.x * scale)
        elif glyph.numberOfContours > 0:
            glyph.coordinates.scale((scale, 1))
            glyph.coordinates.toInt()
        glyph.removeHinting()

    for name in font.getGlyphOrder():
        glyf[name].recalcBounds(glyf)
        advance, _ = hmtx[name]
        hmtx[name] = (round(advance * scale), getattr(glyf[name], 'xMin', 0))

    for variations in font['gvar'].variations.values():
        for var in variations:
            var.coordinates = [
                None if p is None else (round(p[0] * scale), p[1]) for p in var.coordinates
            ]

    for tag in ('HVAR', 'GDEF'):
        store = getattr(font[tag].table, 'VarStore', None) if tag in font else None
        if store:
            for data in store.VarData:
                data.Item = [[round(v * scale) for v in row] for row in data.Item]

    if 'GPOS' in font:
        scale_positions(font['GPOS'].table, scale, set())

    for table in ('fpgm', 'prep', 'cvt '):
        if table in font:
            del font[table]


def rename(font, family):
    """改変版が Noto を名乗らないようにする。著作権(0)と商標(7)の表示は残す"""
    compact = family.replace(' ', '')
    values = {1: family, 3: compact, 4: family, 6: compact, 16: family, 25: compact}
    for record in font['name'].names:
        if record.nameID in values:
            record.string = values[record.nameID]
        elif record.nameID >= 256 and 'Noto' in record.toUnicode():
            record.string = record.toUnicode().replace('NotoSansJP', compact).replace('NotoSans', compact)


def build(source, family, dest, scale=None, ranges=None):
    font = TTFont(CACHE / source, lazy=False)
    axes = {'wght': WEIGHTS}
    if any(a.axisTag == 'wdth' for a in font['fvar'].axes):
        axes['wdth'] = 100
    instance = instancer.instantiateVariableFont(font, axes)
    buffer = io.BytesIO()
    instance.save(buffer)
    font = TTFont(buffer, lazy=False)  # 読み直さないと絞り込みに失敗する
    if ranges:
        options = subset.Options(layout_features='*', name_IDs='*', name_languages='*')
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=subset.parse_unicodes(ranges))
        subsetter.subset(font)
    if scale:
        condense(font, scale)
    rename(font, family)
    font.flavor = 'woff2'
    font.save(OUT / dest)
    print(f'{dest}: {(OUT / dest).stat().st_size / 1024:.0f} KB')


def main():
    fetch()
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)

    faces = (
        ('NotoSans.ttf', 'MyLoot Sans', 'myloot-sans.woff2', {'ranges': LATIN_RANGES}),
        ('NotoSansJP.ttf', 'MyLoot JP', 'myloot-jp.woff2', {'scale': JP_SCALE}),
    )
    rules = []
    for source, family, dest, options in faces:
        build(source, family, dest, **options)
        rules.append(
            '@font-face {\n'
            f"  font-family: '{family}';\n"
            '  font-style: normal;\n'
            '  font-display: swap;\n'
            f'  font-weight: {WEIGHTS[0]} {WEIGHTS[2]};\n'
            f"  src: url(./{dest}) format('woff2');\n"
            '}\n'
        )

    (OUT / 'fonts.css').write_text('\n'.join(rules), encoding='utf-8', newline='\n')
    for name in SOURCES:
        if name.startswith('OFL'):
            shutil.copy(CACHE / name, OUT / name)


if __name__ == '__main__':
    main()
