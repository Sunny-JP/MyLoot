const HALL_ORDER = ['東', '西', '南', '北'];
const collator = new Intl.Collator('ja');

// 例: "東2-チ38b" → 地区:東 / ホール:2 / ブロック:チ / 番号:38 / 枝番:b
const parseSpace = (space: string) => {
  // 全角英数字を半角にそろえ、区切り文字を "-" に統一する
  const text = (space || '').normalize('NFKC').replace(/ホール|地区|\s/g, '').replace(/[‐‑‒–—―−ー]/g, '-');
  // 地区の直後の数字は、後ろに区切りかブロックが続く場合にホール番号とみなす
  const [, hall = '', area = '', block = '', num = '', suffix = ''] =
    text.match(/^([東西南北])?(?:(\d+)(?=\D))?-*([^\d-]*)-*(\d*)(.*)$/) || [];
  const hallIndex = HALL_ORDER.indexOf(hall);

  return {
    isEmpty: text === '',
    hall: hallIndex === -1 ? HALL_ORDER.length : hallIndex,
    area: Number(area),
    block: block.toUpperCase(),
    num: num === '' ? 0 : Number(num),
    suffix: suffix.toLowerCase()
  };
};

// 配置の左から順に、東西南北 → ホール → ブロック → 番号 → ab で比較。配置が未入力のものは末尾
export const compareSpace = (a: string, b: string): number => {
  const x = parseSpace(a);
  const y = parseSpace(b);

  return Number(x.isEmpty) - Number(y.isEmpty)
    || x.hall - y.hall
    || x.area - y.area
    || collator.compare(x.block, y.block)
    || x.num - y.num
    || collator.compare(x.suffix, y.suffix);
};
