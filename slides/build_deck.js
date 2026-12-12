const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const deck = JSON.parse(fs.readFileSync(path.join(__dirname, "deck_data.json"), "utf8"));
const T1 = deck.transformers["1"];
const T2 = deck.transformers["2"];
const OUTPUT = path.join(__dirname, "report.pptx");

const FONT = "Hiragino Sans";
const COLOR = {
  ink: "1C1E20",
  navy: "034579",
  panel: "F1F5FF",
  white: "FFFFFF",
  accent: "285CFF",
  accentLight: "7193FE",
  accentPale: "9FB6FF",
  coverText: "DEE6FE",
  gray: "9C9C9E",
  muted: "4E5052",
  faint: "9C9C9E",
  grid: "E2E2E3",
  accentTint: "D7E5FF",
};
const SERIES = {
  persistence: { name: "今の油温が続く", color: COLOR.gray },
  previous_day: { name: "前日同時刻", color: COLOR.accentPale },
  lightgbm_without_plan: { name: "LightGBM（計画負荷なし）", color: COLOR.navy },
  lightgbm_with_plan: { name: "LightGBM（計画負荷あり）", color: COLOR.accent },
  persistence_upper: { name: "今の油温＋一定の余裕", color: COLOR.gray },
  persistence_hourly_upper: { name: "今の油温＋時刻ごとの余裕（経験則）", color: COLOR.navy },
  lightgbm_upper: { name: "LightGBM の 95% 分位点", color: COLOR.accent },
};
const HORIZON_LABELS = Array.from({ length: 24 }, (_, index) => `${index + 1}`);
const MONTH_LABELS = ["7月", "8月", "9月", "10月", "11月", "12月", "1月", "2月", "3月", "4月", "5月", "6月"];

const at = (values, horizon) => values[horizon - 1];
const fixed = (value, digits = 2) => value.toFixed(digits);
const percent = (value) => `${(value * 100).toFixed(1)}%`;

const t2MarginCutHourly12 = at(T2.upper_margin.persistence_hourly_upper, 12) - at(T2.upper_margin.lightgbm_upper, 12);
const t1MarginCutHourly12 = at(T1.upper_margin.persistence_hourly_upper, 12) - at(T1.upper_margin.lightgbm_upper, 12);
const t2MarginCutNaive6 = at(T2.upper_margin.persistence_upper, 6) - at(T2.upper_margin.lightgbm_upper, 6);
const t1YearDiffs = T1.monthly_target.second_year.map((value, index) => value - T1.monthly_target.first_year[index]);
const t2YearDiffs = T2.monthly_target.second_year.map((value, index) => value - T2.monthly_target.first_year[index]);
const maskedShare = (summary) => percent(summary.masked_target_hours / summary.hours);
const signed = (value, digits = 1) => `${value < 0 ? "−" : "+"}${Math.abs(value).toFixed(digits)}`;
const rangeText = (values, digits = 1) => `${fixed(Math.min(...values), digits)}〜${fixed(Math.max(...values), digits)}`;
function ensure(condition, message) {
  if (!condition) throw new Error(`スライドの文が結果と合わない: ${message}`);
}
const leadingRun = (predicate) => {
  let horizon = 0;
  while (horizon < 24 && predicate(horizon + 1)) horizon += 1;
  return horizon;
};
const hourlyWinsUntil = (summary) =>
  leadingRun((h) => at(summary.upper_margin.persistence_hourly_upper, h) < at(summary.upper_margin.lightgbm_upper, h));
const persistenceWinsUntil = (summary) => leadingRun((h) => at(summary.mae.persistence, h) < at(summary.mae.lightgbm_with_plan, h));
const t1Short = hourlyWinsUntil(T1);
const t2Short = hourlyWinsUntil(T2);
const shortEnd = Math.max(t1Short, t2Short);
const shortByTransformer = `変圧器 1 は 1〜${t1Short}、変圧器 2 は 1〜${t2Short} 時間先`;
const maeCutPercent = (summary, h) => Math.round((1 - at(summary.mae.lightgbm_with_plan, h) / at(summary.mae.persistence, h)) * 100);
const planHorizons = [3, 6, 12, 24];
const t1BestPlanHorizon = planHorizons.reduce((best, h) =>
  at(T1.mae.lightgbm_without_plan, h) - at(T1.mae.lightgbm_with_plan, h) > at(T1.mae.lightgbm_without_plan, best) - at(T1.mae.lightgbm_with_plan, best) ? h : best);
const t1BestPlanGain = at(T1.mae.lightgbm_without_plan, t1BestPlanHorizon) - at(T1.mae.lightgbm_with_plan, t1BestPlanHorizon);
const glitchWindow = deck.quarter_hour_windows.glitch;
const dipWindow = deck.quarter_hour_windows.dip;
const glitchLowest = glitchWindow.values.indexOf(Math.min(...glitchWindow.values));
const glitchDrop = glitchWindow.values[glitchLowest - 1] - glitchWindow.values[glitchLowest];
const otPeaks = [T1.peak_hour.OT, T2.peak_hour.OT];
const correlation = deck.cited.max_anomaly_correlation;
const winterBias = deck.cited.winter_bias_with_absolute_levels;
const allCoverages = [...Object.values(T1.upper_mean_coverage), ...Object.values(T2.upper_mean_coverage)];

for (const summary of [T1, T2]) {
  for (let h = 6; h <= 12; h += 1) {
    ensure(at(summary.upper_margin.lightgbm_upper, h) < at(summary.upper_margin.persistence_hourly_upper, h), `6〜12 時間先で経験則より余裕が小さい（${h} 時間先）`);
  }
}
ensure(t2MarginCutNaive6 > 0, "今の油温だけを見る運用より余裕が小さい");
ensure(t1YearDiffs.every((value) => value < 0), "変圧器 1 の 2 年目は全ての月で低い");
ensure(t1BestPlanGain > 0, "計画負荷で MAE が下がる");

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "変圧器の油温予測 PoC 報告";
pres.author = "ETT 油温予測 PoC";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };

pres.defineSlideMaster({
  title: "COVER",
  background: { color: COLOR.accent },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.3, w: 11.7, h: 1.4, fontSize: 40, bold: true, color: COLOR.white, align: "left", valign: "top" }, text: "" } },
    { placeholder: { options: { name: "subtitle", type: "body", x: 0.8, y: 3.8, w: 11.7, h: 1.0, fontSize: 18, color: COLOR.coverText, align: "left", valign: "top" }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: COLOR.white },
  margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "section", type: "body", x: 0.6, y: 0.32, w: 12.1, h: 0.36, fontSize: 12, bold: true, color: COLOR.accent, valign: "middle", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.72, w: 12.1, h: 1.05, fontSize: 24, bold: true, color: COLOR.ink, align: "left", valign: "top", margin: 0 }, text: "" } },
    { text: { text: "ETT 油温予測 PoC", options: { x: 0.6, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: COLOR.faint, margin: 0 } } },
  ],
  slideNumber: { x: 12.1, y: 7.02, w: 0.6, h: 0.3, fontSize: 10, color: COLOR.faint, align: "right" },
});

function contentSlide(section, sectionTitle, message) {
  const slide = pres.addSlide({ masterName: "CONTENT", sectionTitle });
  slide.addText(section, { placeholder: "section" });
  slide.addText(message, { placeholder: "title" });
  return slide;
}

function text(slide, value, options) {
  slide.addText(value, { isTextBox: true, fontSize: 14, color: COLOR.ink, valign: "top", margin: 0, ...options });
}

function card(slide, name, x, y, w, h, fill) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name,
  });
}

function numberBadge(slide, number, x, y, color = COLOR.accent) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.42, h: 0.42, fill: { color }, line: { color }, objectName: `badge ${number}` });
  slide.addText(String(number), { isTextBox: true, x, y, w: 0.42, h: 0.42, fontSize: 14, bold: true, color: COLOR.white, align: "center", valign: "middle", margin: 0 });
}

function lineChart(slide, { name, x, y, w, h, title, labels, series, valTitle, catTitle, valFormat = "0.0", legend = true }) {
  slide.addChart(
    pres.charts.LINE,
    series.map((item) => ({ name: item.name, labels, values: item.values })),
    {
      x, y, w, h, objectName: name,
      chartColors: series.map((item) => item.color),
      lineSize: 2,
      lineDataSymbol: "none",
      showTitle: true, title, titleFontSize: 13, titleColor: COLOR.ink, titleFontFace: "+mn-lt",
      showLegend: legend, legendPos: "b", legendFontSize: 11, legendColor: COLOR.muted, legendFontFace: "+mn-lt",
      catAxisLabelColor: COLOR.muted, valAxisLabelColor: COLOR.muted,
      catAxisLabelFontSize: 10, valAxisLabelFontSize: 10,
      catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
      valAxisLabelFormatCode: valFormat,
      showValAxisTitle: Boolean(valTitle), valAxisTitle: valTitle, valAxisTitleFontSize: 11, valAxisTitleColor: COLOR.muted, valAxisTitleFontFace: "+mn-lt",
      showCatAxisTitle: Boolean(catTitle), catAxisTitle: catTitle, catAxisTitleFontSize: 11, catAxisTitleColor: COLOR.muted, catAxisTitleFontFace: "+mn-lt",
      valGridLine: { color: COLOR.grid, size: 0.75 },
      catGridLine: { style: "none" },
    },
  );
}

function methodSeries(values, methods) {
  return methods.map((method) => ({ name: SERIES[method].name, color: SERIES[method].color, values: values[method] }));
}

function statBlock(slide, { x, y, w, value, label, color, size = 44 }) {
  text(slide, value, { x, y, w, h: 0.9, fontSize: size, bold: true, color, valign: "bottom" });
  text(slide, label, { x, y: y + 0.95, w, h: 1.0, fontSize: 14, color: COLOR.ink });
}

const cover = pres.addSlide({ masterName: "COVER" });
cover.addShape(pres.shapes.OVAL, { x: 9.2, y: 3.6, w: 5.6, h: 5.6, fill: { color: COLOR.accentLight }, line: { color: COLOR.accentLight }, objectName: "cover circle" });
cover.addText("変圧器の油温予測 PoC 報告", { placeholder: "title" });
cover.addText("数時間先の油温を予測すると、負荷運用の余裕をどれだけ減らせるか", { placeholder: "subtitle" });
cover.addNotes("ETT データセット（ETTh1・ETTh2）を使い、油温の将来予測が負荷運用の判断にどれだけ価値を出せるかを検証した報告。");

pres.addSection({ title: "要約" });
{
  const slide = contentSlide("要約", "要約", "油温予測は 6〜12 時間先の負荷計画で価値があり、同じ安全度のまま余裕を減らせる");
  card(slide, "summary card 1", 0.6, 2.05, 3.85, 3.0, COLOR.accentTint);
  card(slide, "summary card 2", 4.74, 2.05, 3.85, 3.0, COLOR.panel);
  card(slide, "summary card 3", 8.88, 2.05, 3.85, 3.0, COLOR.panel);
  statBlock(slide, { x: 0.9, y: 2.3, w: 3.3, value: `${signed(-t2MarginCutHourly12)}℃`, label: "時刻ごとの経験則と比べて減らせる 12 時間先の余裕（変圧器 2）", color: COLOR.accent });
  statBlock(slide, { x: 5.04, y: 2.3, w: 3.3, value: `${signed(-t2MarginCutNaive6)}℃`, label: "今の油温だけを見る運用と比べて減らせる 6 時間先の余裕（変圧器 2）", color: COLOR.navy });
  statBlock(slide, { x: 9.18, y: 2.3, w: 3.3, value: `1〜${shortEnd} 時間先`, label: "は時刻ごとの経験則で十分。予測を足しても余裕は減らない", color: COLOR.navy, size: 32 });
  const detail = (x, lines) => text(slide, lines.join("\n"), { x, y: 4.0, w: 3.3, h: 0.9, fontSize: 12, color: COLOR.muted });
  detail(0.9, [`経験則 ${fixed(at(T2.upper_margin.persistence_hourly_upper, 12))}℃ → 予測 ${fixed(at(T2.upper_margin.lightgbm_upper, 12))}℃`, `変圧器 1 では ${signed(-t1MarginCutHourly12)}℃`]);
  detail(5.04, [`一定の余裕 ${fixed(at(T2.upper_margin.persistence_upper, 6))}℃ → 予測 ${fixed(at(T2.upper_margin.lightgbm_upper, 6))}℃`, "日周期を知らない運用との差"]);
  detail(9.18, [`変圧器 1：1〜${t1Short} 時間先`, `変圧器 2：1〜${t2Short} 時間先`, `1 時間先（変圧器 2）：${fixed(at(T2.upper_margin.persistence_hourly_upper, 1))}℃ 対 ${fixed(at(T2.upper_margin.lightgbm_upper, 1))}℃`]);
  text(slide, [
    { text: "比べ方：", options: { bold: true } },
    { text: "95% の確率で実測を上回る「上側の見積もり」を作り、実測との差（取っている余裕）を、被覆率を 95% 前後に揃えて比べた。検証は 2017-07〜2018-06 の 12 か月を、毎月それより前のデータで学び直して行った。" },
  ], { x: 0.6, y: 5.35, w: 12.1, h: 1.2, fontSize: 14, color: COLOR.muted });
  slide.addNotes("結論を先に示す。主な比較相手は時刻ごとの経験則を使う運用で、価値は 6〜12 時間先に出る。今の油温だけを見る運用と比べると差はさらに大きい。");
}

pres.addSection({ title: "背景と前提" });
{
  const slide = contentSlide("背景と問い", "背景と前提", "運用者は数時間先の油温が分からないため余裕を大きく取り、変圧器の能力を使い切れていない");
  card(slide, "today", 0.6, 2.05, 5.9, 4.5, COLOR.panel);
  text(slide, "今の負荷配分", { x: 0.95, y: 2.3, w: 5.2, h: 0.45, fontSize: 18, bold: true, color: COLOR.navy });
  const today = ["今の油温を見る", "経験則で温度上昇を見込む", "上がっても安全なように余裕を大きく取る", "能力が余っていても負荷を増やせない"];
  today.forEach((item, index) => {
    numberBadge(slide, index + 1, 0.95, 2.95 + index * 0.85, COLOR.gray);
    text(slide, item, { x: 1.55, y: 2.99 + index * 0.85, w: 4.7, h: 0.5, fontSize: 15 });
  });
  card(slide, "question", 6.83, 2.05, 5.9, 4.5, COLOR.accentTint);
  text(slide, "PoC で確かめたこと", { x: 7.18, y: 2.3, w: 5.2, h: 0.45, fontSize: 18, bold: true, color: COLOR.accent });
  text(slide, "数時間先の油温を予測できれば、同じ安全度のまま、取っている余裕を何℃減らせるか", { x: 7.18, y: 3.0, w: 5.2, h: 1.4, fontSize: 20, bold: true, color: COLOR.ink });
  text(slide, "余裕を減らせた分だけ、変圧器に流せる負荷を増やせる。設備を増やす時期を遅らせ、過熱による停止も前もって避けられる。", { x: 7.18, y: 4.6, w: 5.2, h: 1.5, fontSize: 14, color: COLOR.muted });
  slide.addNotes("課題の構図。余裕の削減幅を価値の指標にした理由も合わせて説明する。");
}
{
  const slide = contentSlide("前提と仮定", "背景と前提", "予測時刻までの負荷は計画値として使い、データに無い情報は仮定を置いて検証した");
  const rows = [
    ["データ", "ETTh1・ETTh2（変圧器 2 台、1 時間ごと、2016-07〜2018-06）。15 分足は外れ値の確認だけに使用"],
    ["前提", "負荷は計画どおりに運用され、計画と実測の差は 1% 未満。予測時刻までの実測負荷を計画値として入力に使う"],
    ["仮定 1", "負荷 6 列は三巻線変圧器の高圧・中圧・低圧の有効電力・無効電力。単位は不明"],
    ["仮定 2", "負の負荷は電力が逆向きに流れる逆潮流（太陽光発電など）とみなし、そのまま使う"],
    ["仮定 3", "油温の上限値は不明。しきい値の超過ではなく、同じ安全度で取る余裕の幅で価値を測る"],
    ["仮定 4", "今のやり方は「今の油温＋過去の上がり幅の 95% 点」で近似する（時刻を考える版を経験則とみなす）"],
    ["仮定 5", "穴埋めや止まった値は、運用ではデータの取り込みで取り除けるとみなす"],
  ];
  slide.addTable(
    rows.map(([label, body], index) => [
      { text: label, options: { bold: true, color: index < 2 ? COLOR.navy : COLOR.accent, fill: { color: index % 2 === 0 ? COLOR.panel : COLOR.white } } },
      { text: body, options: { color: COLOR.ink, fill: { color: index % 2 === 0 ? COLOR.panel : COLOR.white } } },
    ]),
    { x: 0.6, y: 2.0, w: 12.1, colW: [1.6, 10.5], fontSize: 14, rowH: 0.62, valign: "middle", border: { type: "none" }, margin: [0, 0.15, 0, 0.15], objectName: "assumptions" },
  );
  slide.addNotes("課題の内容に関する質問ができないため、分からない所は仮定を置いた。結論はこれらの仮定の上に立つ。");
}

pres.addSection({ title: "データから分かったこと" });
{
  const slide = contentSlide("データから分かったこと ①", "データから分かったこと", `記録には穴埋めや計測の乱れが混ざっており、油温の ${maskedShare(T1)}〜${maskedShare(T2)} を欠損として除いた`);
  const glitch = glitchWindow;
  const dip = dipWindow;
  const hourly = (labels) => labels.map((label) => (label.endsWith(":00") ? String(Number(label.slice(0, 2))) : ""));
  lineChart(slide, { name: "glitch chart", x: 0.6, y: 1.95, w: 6.0, h: 3.0, title: `変圧器 ${glitch.transformer}・${glitch.date}：1 点だけ外れる`, labels: hourly(glitch.labels), series: [{ name: "油温", color: COLOR.accent, values: glitch.values }], valTitle: "℃", catTitle: "時刻（時、15 分ごとの記録）", legend: false });
  lineChart(slide, { name: "dip chart", x: 6.73, y: 1.95, w: 6.0, h: 3.0, title: `変圧器 ${dip.transformer}・${dip.date}：ゆっくり戻る`, labels: hourly(dip.labels), series: [{ name: "油温", color: COLOR.navy, values: dip.values }], valTitle: "℃", catTitle: "時刻（時、15 分ごとの記録）", legend: false });
  const facts = [
    ["31 日の穴埋め", `31 日まである月の最終日（${T1.filled_days} 日・${T1.filled_hours} 時間）は、全ての列が 24 時間同じ値`],
    ["止まった値と外れ", `負荷センサーの値が何週間も止まる。油温が 1 点だけ ${fixed(glitchDrop, 1)}℃ 落ちて戻る（油の熱の時定数から物理的にあり得ない）`],
    ["除いた油温", `変圧器 1 で ${maskedShare(T1)}、変圧器 2 で ${maskedShare(T2)}。そのまま使うと基準の予測が実際より良く見える`],
  ];
  facts.forEach(([label, body], index) => {
    const x = 0.6 + index * 4.14;
    text(slide, label, { x, y: 5.15, w: 3.9, h: 0.4, fontSize: 15, bold: true, color: COLOR.accent });
    text(slide, body, { x, y: 5.55, w: 3.9, h: 1.3, fontSize: 13, color: COLOR.ink });
  });
  slide.addNotes("左は計測の一瞬の乱れなので欠損にした。右は 30 分かけて下がり 1〜2 時間で戻る本物の動きで、夕立などでセンサーが冷えた可能性がある。こちらは残した。");
}
{
  const slide = contentSlide("データから分かったこと ②", "データから分かったこと", "油温は午後に最も高く負荷のピーク（夜）とずれており、外気温の影響が負荷より大きい");
  const hours = Array.from({ length: 24 }, (_, index) => `${index}`);
  [[T1, "変圧器 1", 0.6], [T2, "変圧器 2", 6.73]].forEach(([summary, label, x]) => {
    lineChart(slide, {
      name: `${label} profile`, x, y: 1.95, w: 6.0, h: 3.6,
      title: `${label}：時刻ごとの平均（標準化）`, labels: hours,
      series: [
        { name: "油温", color: COLOR.accent, values: summary.hourly_profile.OT },
        { name: "高圧側の有効電力（HUFL）", color: COLOR.navy, values: summary.hourly_profile.HUFL },
      ],
      catTitle: "時刻", valFormat: "0.0",
    });
  });
  card(slide, "insight", 0.6, 5.75, 12.13, 1.05, COLOR.panel);
  text(slide, [
    { text: `油温のピークは ${Math.min(...otPeaks)}〜${Math.max(...otPeaks)} 時、負荷のピークは変圧器 1 で ${T1.peak_hour.HUFL} 時、変圧器 2 で ${T2.peak_hour.HUFL} 時。`, options: { bold: true } },
    { text: `季節と時刻の影響を除くと、予測時刻までの計画負荷と油温の変化の相関は最大 ${fixed(correlation.value)} にとどまる（${correlation.source}）。計画負荷の効果は線形には小さいと見込まれる。` },
  ], { x: 0.85, y: 5.9, w: 11.6, h: 0.8, fontSize: 14 });
  slide.addNotes("変圧器 1 の負荷は正午前後に負になる（逆潮流）。油温の日周期は外気温や日射に引っ張られていると考えられる。");
}
{
  const slide = contentSlide("データから分かったこと ③", "データから分かったこと", "変圧器 1 は年によって油温の水準が下がっており、水準ではなく変化を予測する必要がある");
  lineChart(slide, {
    name: "year over year", x: 0.6, y: 1.95, w: 7.6, h: 4.7,
    title: "変圧器 1：月ごとの平均油温", labels: MONTH_LABELS,
    series: [
      { name: "1 年目（2016-07〜2017-06）", color: COLOR.gray, values: T1.monthly_target.first_year },
      { name: "2 年目（2017-07〜2018-06）", color: COLOR.accent, values: T1.monthly_target.second_year },
    ],
    valTitle: "℃", valFormat: "0",
  });
  card(slide, "level shift", 8.55, 1.95, 4.18, 2.2, COLOR.accentTint);
  statBlock(slide, { x: 8.85, y: 2.1, w: 3.7, value: `${rangeText(t1YearDiffs.map((value) => -value))}℃`, label: "変圧器 1 の 2 年目は全ての月でこれだけ低い", color: COLOR.accent, size: 32 });
  card(slide, "stable", 8.55, 4.45, 4.18, 2.2, COLOR.panel);
  text(slide, "変圧器 2 は同じ月の差が", { x: 8.85, y: 4.65, w: 3.7, h: 0.4, fontSize: 14 });
  text(slide, `±${fixed(Math.max(...t2YearDiffs.map(Math.abs)), 1)}℃`, { x: 8.85, y: 5.05, w: 3.7, h: 0.8, fontSize: 36, bold: true, color: COLOR.navy });
  text(slide, "に収まる。対策：今の油温との差を特徴量にし、変化量を予測し、毎月学び直す", { x: 8.85, y: 5.85, w: 3.7, h: 0.8, fontSize: 12, color: COLOR.muted });
  slide.addNotes(`過去の油温を水準のまま入れると、前の年の水準に戻る動きを覚えて冬に +${fixed(winterBias.value)}℃ の偏りが出た（${winterBias.source}）。`);
}

pres.addSection({ title: "アプローチ" });
{
  const slide = contentSlide("アプローチ", "アプローチ", "1〜24 時間先を 1 つの LightGBM で予測し、毎月学び直して 12 か月で検証した");
  const steps = [
    ["データを整える", "穴埋め・止まった値・1 点の外れを欠損にする"],
    ["特徴量を作る", "今の油温との差、時刻、過去の負荷、予測時刻までの計画負荷（平均・最大・その時刻）、皮相電力"],
    ["予測する", "LightGBM で変化量を予測。1〜24 時間先を 1 つのモデルで。点予測と 95% 分位点"],
    ["検証する", "2017-07〜2018-06 を月ごとに、それより前のデータだけで学び直して予測"],
  ];
  steps.forEach(([title, body], index) => {
    const x = 0.6 + index * 3.1;
    card(slide, `step ${index + 1}`, x, 2.0, 2.85, 2.75, index === 2 ? COLOR.accentTint : COLOR.panel);
    numberBadge(slide, index + 1, x + 0.25, 2.2, index === 2 ? COLOR.accent : COLOR.navy);
    text(slide, title, { x: x + 0.25, y: 2.8, w: 2.4, h: 0.45, fontSize: 16, bold: true, color: COLOR.navy });
    text(slide, body, { x: x + 0.25, y: 3.3, w: 2.4, h: 1.4, fontSize: 13 });
    if (index < steps.length - 1) {
      slide.addShape(pres.shapes.CHEVRON, { x: x + 2.92, y: 3.22, w: 0.14, h: 0.3, fill: { color: COLOR.gray }, line: { color: COLOR.gray }, objectName: `arrow ${index + 1}` });
    }
  });
  text(slide, "比べる相手（今のやり方の代わり）", { x: 0.6, y: 5.05, w: 12.1, h: 0.4, fontSize: 16, bold: true, color: COLOR.navy });
  const baselines = [
    ["点予測", "今の油温が続く ／ 前日同時刻の油温"],
    ["95% の上側", "今の油温＋一定の余裕 ／ 今の油温＋時刻ごとの余裕（経験則）"],
    ["揃え方", "全ての手法が予測を出せる組で比べ、上側は被覆率を 95% 前後に揃える"],
  ];
  baselines.forEach(([label, body], index) => {
    text(slide, label, { x: 0.6 + index * 4.14, y: 5.5, w: 3.9, h: 0.4, fontSize: 14, bold: true, color: COLOR.accent });
    text(slide, body, { x: 0.6 + index * 4.14, y: 5.9, w: 3.9, h: 0.9, fontSize: 13 });
  });
  slide.addNotes("設計判断は docs/adr に ADR として残している。計画負荷は課題の前提で使ってよい情報。");
}

pres.addSection({ title: "結果" });
{
  const slide = contentSlide("結果 ① 予測の精度", "結果", `数時間より先で基準より当たり、12 時間先の誤差は変圧器 2 で ${maeCutPercent(T2, 12)}%、変圧器 1 で ${maeCutPercent(T1, 12)}% 下がった`);
  const methods = ["persistence", "previous_day", "lightgbm_without_plan", "lightgbm_with_plan"];
  lineChart(slide, { name: "mae t1", x: 0.6, y: 1.95, w: 6.0, h: 4.0, title: "変圧器 1：予測の範囲ごとの MAE", labels: HORIZON_LABELS, series: methodSeries(T1.mae, methods), valTitle: "MAE（℃）", catTitle: "何時間先か" });
  lineChart(slide, { name: "mae t2", x: 6.73, y: 1.95, w: 6.0, h: 4.0, title: "変圧器 2：予測の範囲ごとの MAE", labels: HORIZON_LABELS, series: methodSeries(T2.mae, methods), valTitle: "MAE（℃）", catTitle: "何時間先か" });
  text(slide, [
    { text: `変圧器 1 の 1〜${persistenceWinsUntil(T1)} 時間先は「今の油温が続く」の方が良い。`, options: { bold: true } },
    { text: `油温は 1 時間ではほとんど動かない。24 時間先はどの手法も前日同時刻と同じ程度（変圧器 2 で ${fixed(at(T2.mae.lightgbm_with_plan, 24))}℃ 対 ${fixed(at(T2.mae.previous_day, 24))}℃）。` },
  ], { x: 0.6, y: 6.1, w: 12.1, h: 0.75, fontSize: 14 });
  slide.addNotes("全ての手法が予測を出せる起点と予測の範囲の組だけで比べている。");
}
{
  const slide = contentSlide("結果 ② 計画負荷の効果", "結果", "計画負荷を入れた上乗せは小さく、油温を動かす主な要因は負荷以外にある");
  const horizons = [3, 6, 12, 24];
  const barData = [
    { name: "計画負荷なし", labels: horizons.map((h) => `変圧器1 ${h}h`).concat(horizons.map((h) => `変圧器2 ${h}h`)), values: horizons.map((h) => at(T1.mae.lightgbm_without_plan, h)).concat(horizons.map((h) => at(T2.mae.lightgbm_without_plan, h))) },
    { name: "計画負荷あり", labels: horizons.map((h) => `変圧器1 ${h}h`).concat(horizons.map((h) => `変圧器2 ${h}h`)), values: horizons.map((h) => at(T1.mae.lightgbm_with_plan, h)).concat(horizons.map((h) => at(T2.mae.lightgbm_with_plan, h))) },
  ];
  slide.addChart(pres.charts.BAR, barData, {
    x: 0.6, y: 1.95, w: 8.0, h: 4.8, objectName: "plan effect", barDir: "col", barGrouping: "clustered",
    chartColors: [COLOR.navy, COLOR.accent],
    showTitle: true, title: "LightGBM の MAE（℃）", titleFontSize: 13, titleColor: COLOR.ink, titleFontFace: "+mn-lt",
    barGapWidthPct: 60,
    showLegend: true, legendPos: "b", legendFontSize: 11, legendColor: COLOR.muted, legendFontFace: "+mn-lt",
    catAxisLabelColor: COLOR.muted, valAxisLabelColor: COLOR.muted, catAxisLabelFontSize: 10, valAxisLabelFontSize: 10,
    catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valAxisLabelFormatCode: "0.0",
    valGridLine: { color: COLOR.grid, size: 0.75 }, catGridLine: { style: "none" },
  });
  card(slide, "plan card", 8.9, 1.95, 3.83, 4.8, COLOR.panel);
  statBlock(slide, { x: 9.2, y: 2.2, w: 3.3, value: `${fixed(at(T1.mae.lightgbm_without_plan, t1BestPlanHorizon))}→${fixed(at(T1.mae.lightgbm_with_plan, t1BestPlanHorizon))}`, label: `変圧器 1・${t1BestPlanHorizon} 時間先の MAE（℃）。計画負荷が最も効いた所でも差は ${fixed(t1BestPlanGain)}℃`, color: COLOR.accent, size: 34 });
  text(slide, "EDA で見た「季節と時刻を除くと計画負荷と油温の変化の相関が弱い」ことと合う。外気温などデータに無い要因が大きい。", { x: 9.2, y: 4.55, w: 3.3, h: 2.0, fontSize: 13, color: COLOR.muted });
  slide.addNotes("計画負荷は課題の前提で使える情報だが、このデータでは予測を大きくは良くしなかった。負荷の幅が小さく、油温の動きの大半が外気温で決まっているためと考えられる。");
}
{
  const slide = contentSlide("結果 ③ 運用上の価値", "結果", `同じ 95% の安全度で、6〜12 時間先の余裕を経験則より減らせる。${shortByTransformer}は経験則が勝つ`);
  const methods = ["persistence_upper", "persistence_hourly_upper", "lightgbm_upper"];
  lineChart(slide, { name: "margin t1", x: 0.6, y: 1.95, w: 6.0, h: 4.0, title: "変圧器 1：取っている余裕（上側 − 実測）", labels: HORIZON_LABELS, series: methodSeries(T1.upper_margin, methods), valTitle: "余裕（℃）", catTitle: "何時間先か" });
  lineChart(slide, { name: "margin t2", x: 6.73, y: 1.95, w: 6.0, h: 4.0, title: "変圧器 2：取っている余裕（上側 − 実測）", labels: HORIZON_LABELS, series: methodSeries(T2.upper_margin, methods), valTitle: "余裕（℃）", catTitle: "何時間先か" });
  text(slide, [
    { text: `12 時間先で、変圧器 2 は ${fixed(t2MarginCutHourly12, 1)}℃、変圧器 1 は ${fixed(t1MarginCutHourly12, 1)}℃ 余裕を減らせる（経験則比）。`, options: { bold: true } },
    { text: `被覆率は 1〜24 時間先の平均で ${percent(Math.min(...allCoverages))}〜${percent(Math.max(...allCoverages))}。` },
  ], { x: 0.6, y: 6.1, w: 12.1, h: 0.75, fontSize: 14 });
  slide.addNotes(`余裕が小さいほど能力を使い切れる。${shortByTransformer}は、LightGBM の上側の見積もりが時刻ごとの経験則より広い。今後の改善点。`);
}

pres.addSection({ title: "考察と今後" });
{
  const slide = contentSlide("工夫した点と設計判断", "考察と今後", "誤った見え方を防ぐ設計が、結果の信頼性を支えている");
  const items = [
    ["水準ではなく差で入れる", `過去の油温を今の油温との差で入れた。水準のままだと前の年の水準に戻る動きを覚え、冬に +${fixed(winterBias.value)}℃ の偏りが出た`],
    ["壊れた値を除く", "穴埋めや止まった値をそのまま使うと、値が動かない区間で基準の予測が完璧に当たり、基準を良く見せてしまう"],
    ["未来の値を使わない", "学習には評価する月より前だけを渡す。未来の油温を書き換えても予測が変わらないことをテストで確かめた"],
    ["被覆率を揃えて比べる", "揃えないと、余裕が小さいのが精度のおかげか、安全度を下げたせいか区別できない。全ての手法に同じ補正をかけた"],
  ];
  items.forEach(([title, body], index) => {
    const x = 0.6 + (index % 2) * 6.13;
    const y = 2.0 + Math.floor(index / 2) * 2.45;
    card(slide, `idea ${index + 1}`, x, y, 6.0, 2.2, COLOR.panel);
    numberBadge(slide, index + 1, x + 0.3, y + 0.3);
    text(slide, title, { x: x + 0.9, y: y + 0.32, w: 4.8, h: 0.45, fontSize: 17, bold: true, color: COLOR.navy });
    text(slide, body, { x: x + 0.9, y: y + 0.85, w: 4.8, h: 1.2, fontSize: 13 });
  });
  slide.addNotes("どの判断も docs/adr に ADR として、比べた案と選んだ理由を残している。");
}
{
  const slide = contentSlide("現時点の限界", "考察と今後", "外気温が無いことと、短い範囲の上側の見積もりが現時点の主な限界である");
  const limits = [
    ["外気温・日射がデータに無い", "油温の日周期と季節の動きの多くを説明できず、予測の誤差の大部分を占める"],
    [`1〜${shortEnd} 時間先の上側の見積もり`, "時刻ごとの経験則より余裕が広い（変圧器 2 の 1 時間先で " + fixed(at(T2.upper_margin.persistence_hourly_upper, 1)) + "℃ 対 " + fixed(at(T2.upper_margin.lightgbm_upper, 1)) + "℃）"],
    ["余裕を負荷に換算できていない", "油温の上限値と変圧器の定格が分からず、減らした余裕で何 MW 増やせるかは示せていない"],
    ["検証の範囲が狭い", "変圧器 2 台・2 年分だけ。ハイパーパラメータは固定で、調整していない"],
    ["欠損の判定は後の値を見ている", "評価では後から信頼できると分かった時刻だけを採点している"],
  ];
  limits.forEach(([title, body], index) => {
    const y = 2.0 + index * 0.95;
    numberBadge(slide, index + 1, 0.6, y + 0.05, COLOR.navy);
    text(slide, title, { x: 1.25, y: y + 0.07, w: 4.2, h: 0.5, fontSize: 15, bold: true, color: COLOR.navy });
    text(slide, body, { x: 5.5, y: y + 0.09, w: 7.2, h: 0.75, fontSize: 13 });
  });
  slide.addNotes("限界はそのまま今後の改善方針につながる。");
}
{
  const slide = contentSlide("今後の改善方針", "考察と今後", "気象データの追加と、実運用に並べた試行で価値を確かめたい");
  const phases = [
    ["すぐに", COLOR.accent, ["気象データ（外気温・日射）を加える。使う場合は出典を明記する", `1〜${shortEnd} 時間先は時刻ごとの経験則と組み合わせ、時刻ごとに補正する`, "ハイパーパラメータを評価期間より前のデータで調整する"]],
    ["次に", COLOR.navy, ["運用に並べて予測を出す試行（実際の配分は変えない）", "油温の上限値と定格から、減らせる余裕を負荷（MW）に換算する", "他の変圧器にも同じ手順で当てはめる"]],
    ["その先", COLOR.muted, ["物理の熱モデル（IEC 60076-7）と組み合わせ、未知の負荷にも強くする", "予測を負荷配分の計画に組み込み、余裕を動的に決める"]],
  ];
  phases.forEach(([title, color, items], index) => {
    const x = 0.6 + index * 4.14;
    card(slide, `phase ${index + 1}`, x, 2.0, 3.9, 3.35, COLOR.panel);
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.3, y: 2.25, w: 1.5, h: 0.5, rectRadius: 0.1, fill: { color }, line: { color }, objectName: `phase label ${index + 1}` });
    text(slide, title, { x: x + 0.3, y: 2.25, w: 1.5, h: 0.5, fontSize: 15, bold: true, color: COLOR.white, align: "center", valign: "middle" });
    text(slide, items.map((item, itemIndex) => ({ text: item, options: { bullet: true, breakLine: itemIndex < items.length - 1 } })), { x: x + 0.3, y: 3.0, w: 3.35, h: 2.25, fontSize: 13, paraSpaceAfter: 8 });
  });
  card(slide, "first step", 0.6, 5.6, 12.13, 1.15, COLOR.accentTint);
  text(slide, [
    { text: "最初の一歩：", options: { bold: true, color: COLOR.accent } },
    { text: "気象データを加えた版で同じ 12 か月の検証をやり直し、時刻ごとの経験則との差が短い範囲でも出るかを確かめる。" },
  ], { x: 0.9, y: 5.82, w: 11.5, h: 0.75, fontSize: 15 });
  slide.addNotes("気象データは出典を明記して加える。まずは運用を変えない並行試行で、予測と実際の油温を比べたい。");
}

pres.addSection({ title: "付録" });
{
  const slide = contentSlide("付録", "付録", "予測の範囲ごとの結果と、再現の手順");
  const horizons = [1, 3, 6, 12, 24];
  const header = ["何時間先か", ...horizons.map((h) => `${h}h`)].map((value, index) => ({ text: value, options: { bold: true, color: COLOR.white, fill: { color: COLOR.navy }, align: index === 0 ? "left" : "right" } }));
  const row = (label, values) => [{ text: label, options: { bold: true } }, ...horizons.map((h) => ({ text: fixed(at(values, h)), options: { align: "right" } }))];
  const rows = [
    header,
    row("変圧器 1 MAE：今の油温が続く", T1.mae.persistence),
    row("変圧器 1 MAE：LightGBM（計画あり）", T1.mae.lightgbm_with_plan),
    row("変圧器 2 MAE：今の油温が続く", T2.mae.persistence),
    row("変圧器 2 MAE：LightGBM（計画あり）", T2.mae.lightgbm_with_plan),
    row("変圧器 1 余裕：経験則", T1.upper_margin.persistence_hourly_upper),
    row("変圧器 1 余裕：LightGBM", T1.upper_margin.lightgbm_upper),
    row("変圧器 2 余裕：経験則", T2.upper_margin.persistence_hourly_upper),
    row("変圧器 2 余裕：LightGBM", T2.upper_margin.lightgbm_upper),
  ];
  slide.addTable(rows, { x: 0.6, y: 1.95, w: 8.2, colW: [3.7, 0.9, 0.9, 0.9, 0.9, 0.9], fontSize: 12, rowH: 0.42, color: COLOR.ink, border: { type: "solid", pt: 0.5, color: COLOR.grid }, valign: "middle", objectName: "results table" });
  card(slide, "reproduce", 9.1, 1.95, 3.63, 4.8, COLOR.panel);
  text(slide, "再現の手順", { x: 9.35, y: 2.15, w: 3.2, h: 0.4, fontSize: 15, bold: true, color: COLOR.navy });
  const steps = [
    "ETT の CSV を data/ に置く",
    "uv sync",
    "uv run python -m ett_forecast.report --data-dir data --output-dir results",
    "uv run python -m ett_forecast.slide_data",
    "npm install --prefix slides",
    "npm run build --prefix slides",
    "npm run pdf --prefix slides",
  ];
  text(slide, steps.map((step, index) => ({ text: `${index + 1}. ${step}`, options: { breakLine: index < steps.length - 1 } })), { x: 9.35, y: 2.65, w: 3.2, h: 2.9, fontSize: 10, paraSpaceAfter: 4, color: COLOR.ink });
  text(slide, "設計判断は docs/adr/、EDA は notebooks/01_eda.ipynb", { x: 9.35, y: 5.75, w: 3.2, h: 1.2, fontSize: 12, color: COLOR.muted });
  slide.addNotes("数字は全て slides/deck_data.json から読み込んでいる。");
}

pres.writeFile({ fileName: OUTPUT }).then(() => console.log(`wrote ${OUTPUT}`));
