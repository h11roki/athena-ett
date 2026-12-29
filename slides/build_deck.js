// 要件: 進めて良いよ。でも、
//   Anthropic公式が、AIの『スライドがダサい問題』を終わらせにきた。
//
//   その名は「pptx」（スライド作成スキル）。
//
//   ・GitHubで19.4万スター
//   ・インストール数は約25.5万（公式スキルで3位）
//   ・誰でも使える形で、Anthropicが公開
//
//   AIに資料を頼むと、毎回同じものが出てくる。
//
//   → 白い背景に、箇条書きだけ
//   → とりあえず青
//   → タイトルの下に、お決まりの線
//   → 文字がはみ出したまま
//
//   pptxスキルは、これを根元から変える。
//
//   AIに、作り始める前に「誰に見せる資料か」を考えさせ、配色・文字・ページの作りまで決めさせる。
//   最後は、AIが全ページを自分の目で見直して、はみ出しやズレを直す。
//
//   使い道に合わせて、資料の作りごと変わる。
//   → 投資家向け：勢いと数字で押す
//   → 経営会議：重厚で信頼感
//   → 営業提案：明るく前向き
//   → 決算説明：端正で上品
//   → 採用説明会：親しみやすく温かい
//   → 社内研修：すっきり見やすい
//
//   グラフも表も、PowerPointの部品のまま出てくる。
//   だから、数字を書き換えればそのまま仕事で使える。
//
//   使い方：
//   1. 下の1行を実行
//   npx skills add https://github.com/anthropics/skills --skill pptx
//   2. 作りたい資料の内容を書く
//   3. 使い道と雰囲気を選ぶ
//   4. スライドが完成
//
//   一度入れれば、あとは毎回使える。
//
//   25万インストールが、答え。これ使って
// 要件: [REDACTED]
//   デザインこれ真似してもいいんじゃない？この会社の業務をする想定ですし。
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
  cyan: "1BA3C6",
  coverText: "DEE6FE",
  gray: "9C9C9E",
  muted: "4E5052",
  grid: "E2E2E3",
  accentTint: "D7E5FF",
};
const SERIES = {
  persistence: { name: "今の油温が続く", color: COLOR.gray },
  previous_day: { name: "前日同時刻", color: COLOR.cyan },
  persistence_hourly: { name: "時刻ごとの経験則", color: COLOR.navy },
  lightgbm_with_plan: { name: "LightGBM（計画負荷あり）", color: COLOR.accent },
  persistence_upper: { name: "今の油温＋一定の余裕", color: COLOR.gray },
  persistence_hourly_upper: { name: "今の油温＋時刻ごとの余裕（経験則）", color: COLOR.navy },
  lightgbm_upper: { name: "LightGBM の 95% 分位点（予測）", color: COLOR.accent },
};
const HORIZON_LABELS = Array.from({ length: 24 }, (_, index) => `${index + 1}`);
const LAST_HORIZON = HORIZON_LABELS.length;
const MONTH_LABELS = ["7月", "8月", "9月", "10月", "11月", "12月", "1月", "2月", "3月", "4月", "5月", "6月"];
const LOAD_AXIS = { min: -0.4, max: 0.3 };
const EXPERIENCE_POINT = "persistence_hourly";
const POINT_BASELINES = ["persistence", "previous_day", EXPERIENCE_POINT];
const EXPERIENCE = "persistence_hourly_upper";
const FORECAST = "lightgbm_upper";

const at = (values, horizon) => values[horizon - 1];
const fixed = (value, digits = 2) => value.toFixed(digits);
const percent = (value) => `${(value * 100).toFixed(1)}%`;
const signed = (value, digits = 1) => `${value < 0 ? "−" : "+"}${Math.abs(value).toFixed(digits)}`;
const rangeText = (values, digits = 1) => `${fixed(Math.min(...values), digits)}〜${fixed(Math.max(...values), digits)}`;
const maskedShare = (summary) => percent(summary.masked_target_hours / summary.hours);
const leadingRun = (predicate) => {
  let horizon = 0;
  while (horizon < LAST_HORIZON && predicate(horizon + 1)) horizon += 1;
  return horizon;
};
const range = (from, to) => Array.from({ length: to - from + 1 }, (_, index) => from + index);
const includesZero = (interval, h) => at(interval.low, h) <= 0 && at(interval.high, h) >= 0;
const signedInterval = (interval, h) => `${signed(at(interval.low, h), 2)}〜${signed(at(interval.high, h), 2)}℃`;
const percentRange = (values) => `${Math.round(Math.min(...values) * 100)}〜${Math.round(Math.max(...values) * 100)}%`;
function ensure(condition, message) {
  if (!condition) throw new Error(`スライドの文が結果と合わない: ${message}`);
}

const marginCut = (summary, baseline, h) => at(summary.upper_margin[baseline], h) - at(summary.upper_margin[FORECAST], h);
const marginCutPercent = (summary, h) => `${signed((-marginCut(summary, EXPERIENCE, h) / at(summary.upper_margin[EXPERIENCE], h)) * 100, 0)}%`;
const cutInterval = (interval, h) => `${fixed(-at(interval.high, h))}〜${fixed(-at(interval.low, h))}℃`;
const reliableUntil = (summary) => leadingRun((h) => at(summary.margin_difference_interval.high, h) < 0);
const bestBaseline = (summary, h) => Math.min(...POINT_BASELINES.map((method) => at(summary.mae[method], h)));
const maeCutPercent = (summary, h) => Math.round((1 - at(summary.mae.lightgbm_with_plan, h) / bestBaseline(summary, h)) * 100);
const beatsBaselinesUntil = (summary) =>
  leadingRun((h) => POINT_BASELINES.every((method) => at(summary.baseline_difference_interval[method].high, h) < 0));
const gainOverNoLoad = (summary, method) => summary.mae.lightgbm_without_load.map((value, index) => value - summary.mae[method][index]);
const afternoonCut = (summary, h) =>
  at(summary.afternoon.margin_at_same_coverage[EXPERIENCE], h) - at(summary.afternoon.margin_at_same_coverage[FORECAST], h);

const provenUntil = Math.min(reliableUntil(T1), reliableUntil(T2));
const unprovenT1 = range(1, LAST_HORIZON).filter((h) => includesZero(T1.margin_difference_interval, h));
const stricterCut = (summary, h) =>
  at(summary.margin_at_stricter_coverage[EXPERIENCE], h) - at(summary.margin_at_stricter_coverage[FORECAST], h);
const t1WinsUntil = beatsBaselinesUntil(T1);
const t2WinsUntil = beatsBaselinesUntil(T2);
const loadGains = [T1, T2].map((summary) => ({
  lightgbm_without_plan: gainOverNoLoad(summary, "lightgbm_without_plan"),
  lightgbm_with_plan: gainOverNoLoad(summary, "lightgbm_with_plan"),
}));
const allLoadGains = loadGains.flatMap((gains) => Object.values(gains).flat());
const largestLoadGain = Math.max(...allLoadGains);
const loadHurtsUntil = leadingRun((h) => at(T2.load_effect_interval.low, h) > 0);
const LOAD_PROVEN_FROM = 13;
const afternoonCoverage = (summary, horizon, method, months) =>
  summary.afternoon.monthly_coverage[horizon][method].filter((_, index) => months.includes(MONTH_LABELS[index]));
const otherMonths = (months) => MONTH_LABELS.filter((month) => !months.includes(month));
const T2_SHORT_MONTHS = ["12月", "3月", "4月"];
const T1_SHORT_MONTHS = ["7月", "8月", "9月"];
const t2ShortCoverage = afternoonCoverage(T2, 6, FORECAST, T2_SHORT_MONTHS);
const t1ShortCoverage = afternoonCoverage(T1, 12, FORECAST, T1_SHORT_MONTHS);
const t2RuleShortCoverage = afternoonCoverage(T2, 6, EXPERIENCE, ["3月", "4月"]);
const MORNING_SHORT_UNTIL = 4;
const t2MorningShort = T2.morning_coverage[FORECAST].slice(0, MORNING_SHORT_UNTIL);
const switchedCut = (summary, h) => at(summary.upper_margin[EXPERIENCE], h) - at(summary.hourly_rule_in_afternoon_margin, h);
const t1YearDrops = T1.monthly_target.second_year.map((value, index) => T1.monthly_target.first_year[index] - value);
const t2YearDiffs = T2.monthly_target.second_year.map((value, index) => value - T2.monthly_target.first_year[index]);
const glitchWindow = deck.quarter_hour_windows.glitch;
const dipWindow = deck.quarter_hour_windows.dip;
const glitchLowest = glitchWindow.values.indexOf(Math.min(...glitchWindow.values));
const glitchDrop = glitchWindow.values[glitchLowest - 1] - glitchWindow.values[glitchLowest];
const otPeaks = [T1.peak_hour.OT, T2.peak_hour.OT];
const correlation = deck.cited.strongest_anomaly_correlation;
const winterBias = deck.cited.winter_bias_with_absolute_levels;
const designMae = deck.cited.one_hour_mae_by_design;
const yearChange = T1.monthly_apparent_power.second_year.map((value, index) => value / T1.monthly_apparent_power.first_year[index] - 1);
const LOAD_FELL_MONTHS = ["7月", "8月", "9月"];
const LOAD_ROSE_MONTHS = ["12月", "1月", "2月", "3月", "4月", "5月", "6月"];
const loadChange = (months) => yearChange.filter((_, index) => months.includes(MONTH_LABELS[index]));
const hotBestBaseline = Math.min(...POINT_BASELINES.map((method) => at(T2.high_temperature.mae[method], 6)));
const allCoverages = [T1, T2].flatMap((summary) => Object.values(summary.upper_coverage).flat());

ensure(unprovenT1.length === 1 && unprovenT1[0] > provenUntil, "変圧器 1 で差があると言えないのは、境目より先の 1 つの時間だけ");
ensure(reliableUntil(T2) === provenUntil && range(provenUntil + 1, LAST_HORIZON).every((h) => includesZero(T2.margin_difference_interval, h)), "変圧器 2 は、境目より先の全ての時間で差があるとは言えない");
ensure(provenUntil >= 12, "12 時間先まで、2 台とも経験則より余裕が小さい（差の 95% 区間が 0 を含まない）");
ensure([T1, T2].every((summary) => range(1, provenUntil).every((h) => stricterCut(summary, h) > 0)), "99% に揃えても、境目まで 2 台とも経験則より余裕が小さい");
ensure(t1WinsUntil >= 12 && t2WinsUntil >= 12, "2 台とも 12 時間先まで 3 つの基準より誤差が小さい（差の 95% 区間が 0 を含まない）");
ensure([[T1, t1WinsUntil], [T2, t2WinsUntil]].every(([summary, until]) => range(until + 1, LAST_HORIZON).every((h) => includesZero(summary.baseline_difference_interval.previous_day, h))), "基準に勝つ範囲より先は、前日同時刻と差があるとは言えない");
ensure([T1, T2].every((summary) => bestBaseline(summary, 6) === at(summary.mae[EXPERIENCE_POINT], 6)), "6 時間先で一番良い基準は、2 台とも時刻ごとの経験則");
ensure(at(T2.high_temperature.mae.lightgbm_with_plan, 6) < hotBestBaseline, "変圧器 2 の高温時の 6 時間先は、一番良い基準より誤差が小さい");
ensure(largestLoadGain === at(loadGains[0].lightgbm_with_plan, 24), "負荷の情報の改善は変圧器 1 の 24 時間先が最大");
ensure(Math.min(...allLoadGains) > LOAD_AXIS.min && largestLoadGain < LOAD_AXIS.max, "負荷の効果のグラフが軸に収まる");
ensure(range(LOAD_PROVEN_FROM, LAST_HORIZON).every((h) => at(T1.load_effect_interval.high, h) < 0), "変圧器 1 は 13 時間先から先で、負荷の情報の改善の区間が 0 を含まない");
ensure(loadHurtsUntil >= 12, "変圧器 2 は 12 時間先まで、負荷の列を全て外した方が誤差が小さい");
ensure(correlation.active_power < 0 && correlation.apparent_power > 0, "変圧器 1 の油温の変化との相関は、有効電力が負、皮相電力が正");
ensure(t1YearDrops.every((value) => value > 0), "変圧器 1 の 2 年目は全ての月で低い");
ensure(Math.max(...loadChange(LOAD_FELL_MONTHS)) < 0 && Math.min(...loadChange(LOAD_ROSE_MONTHS)) > 0, "変圧器 1 の皮相電力は、2 年目に 7〜9 月は全て減り、12〜6 月は全て増えた");
ensure(Math.max(...T2.afternoon.upper_coverage[FORECAST]) < 0.95, "変圧器 2 の午後は、年平均でも全ての時間で 95% に足りない");
ensure(Math.max(...t2ShortCoverage) < Math.min(...afternoonCoverage(T2, 6, FORECAST, otherMonths(T2_SHORT_MONTHS))), "変圧器 2 の午後の不足は 12 月と 3〜4 月に大きい");
ensure(afternoonCoverage(T2, 6, EXPERIENCE, T2_SHORT_MONTHS).every((value) => value < 0.95), "変圧器 2 の 12 月と 3〜4 月の午後は、経験則も 95% に届かない");
ensure(Math.min(...T1.afternoon.upper_coverage[FORECAST]) >= 0.95, "変圧器 1 の午後は、年平均では 95% を満たす");
ensure(Math.max(...t1ShortCoverage) < 0.95 && Math.min(...afternoonCoverage(T1, 12, FORECAST, otherMonths(T1_SHORT_MONTHS))) >= 0.95, "変圧器 1 の午後の 12 時間先は、7〜9 月だけ 95% に足りない");
ensure(Math.min(...afternoonCoverage(T1, 6, FORECAST, T1_SHORT_MONTHS)) >= 0.93, "変圧器 1 の 7〜9 月の午後の 6 時間先は、予測もほぼ 95% を満たす");
ensure([T1, T2].every((summary) => afternoonCut(summary, 12) > 0 && includesZero(summary.afternoon.margin_difference_interval, 12)), "午後に揃え直すと、12 時間先は 2 台とも差があるとは言えない");
ensure(range(1, LAST_HORIZON).filter((h) => includesZero(T2.afternoon.margin_difference_interval, h)).join() === [7, ...range(12, 23)].join(), "変圧器 2 の午後で差があると言えないのは、7 時間先と 12〜23 時間先");
ensure(T2.morning_coverage[FORECAST].every((value, index) => value < 0.95 === index < MORNING_SHORT_UNTIL), "変圧器 2 の 9〜11 時は、1〜4 時間先だけ 95% に足りない");
ensure(leadingRun((h) => at(T2.hourly_rule_in_afternoon_difference_interval.high, h) < 0) === provenUntil, "午後だけ経験則にしても、変圧器 2 は同じ時間先まで余裕が小さい（差の 95% 区間が 0 を含まない）");
ensure([T1, T2].every((summary) => range(1, LAST_HORIZON).every((h) => at(summary.upper_coverage[FORECAST], h) >= at(summary.upper_coverage[EXPERIENCE], h))), "予測の被覆率は、2 台とも全ての時間で経験則を下回らない");
ensure(range(1, LAST_HORIZON).filter((h) => at(T1.afternoon.summer_coverage[FORECAST], h) < 0.95).join() === [3, 5, ...range(7, LAST_HORIZON)].join(), "変圧器 1 の 7〜9 月の午後に足りないのは、3・5 時間先と 7 時間先から先");
ensure(T1.high_temperature.scored_hours < 100, "変圧器 1 の高温域は件数が少ない");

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
    { text: { text: "ETT 油温予測 PoC", options: { x: 0.6, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: COLOR.gray, margin: 0 } } },
  ],
  slideNumber: { x: 12.1, y: 7.02, w: 0.6, h: 0.3, fontSize: 10, color: COLOR.gray, align: "right" },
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

function lineChart(slide, { name, x, y, w, h, title, labels, series, valTitle, catTitle, valFormat = "0.0", valMin, valMax, valStep, legend = true }) {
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
      valAxisLabelFormatCode: valFormat, valAxisMinVal: valMin, valAxisMaxVal: valMax, valAxisMajorUnit: valStep,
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
cover.addNotes("公開データ ETT（ETTh1・ETTh2）で、数時間先の油温を予測すると、取っている余裕を何℃減らせるかを確かめた報告。");

pres.addSection({ title: "要約" });
{
  const slide = contentSlide("要約", "要約", `油温を予測すれば、年平均で同じ 95% の安全度のまま、\n${provenUntil} 時間先まで経験則より余裕を減らせる`);
  card(slide, "summary card 1", 0.6, 1.95, 3.85, 3.1, COLOR.accentTint);
  card(slide, "summary card 2", 4.74, 1.95, 3.85, 3.1, COLOR.panel);
  card(slide, "summary card 3", 8.88, 1.95, 3.85, 3.1, COLOR.panel);
  statBlock(slide, { x: 0.9, y: 2.0, w: 3.3, value: `${signed(-marginCut(T2, EXPERIENCE, 12), 2)}℃`, label: "予測を全ての時刻で使うと、時刻ごとの経験則より減らせる 12 時間先の余裕（変圧器 2）", color: COLOR.accent, size: 40 });
  statBlock(slide, { x: 5.04, y: 2.0, w: 3.3, value: `${signed(-afternoonCut(T2, 12), 2)}℃`, label: `午後（12〜17 時）は 12 時間先の被覆率が ${percent(at(T2.afternoon.upper_coverage[FORECAST], 12))} に下がる。95% に揃え直した差（変圧器 2）`, color: COLOR.navy, size: 40 });
  statBlock(slide, { x: 9.18, y: 2.0, w: 3.3, value: `${signed(-switchedCut(T2, 12), 2)}℃`, label: "当面の使い方（予測する時刻が午後なら経験則）で減らせる 12 時間先の余裕（変圧器 2）", color: COLOR.navy, size: 40 });
  const detail = (x, lines) => text(slide, lines.join("\n"), { x, y: 4.02, w: 3.35, h: 0.9, fontSize: 12, color: COLOR.muted });
  detail(0.9, [`経験則 ${fixed(at(T2.upper_margin[EXPERIENCE], 12))}℃ → 予測 ${fixed(at(T2.upper_margin[FORECAST], 12))}℃（${marginCutPercent(T2, 12)}）`, `変圧器 1 は ${signed(-marginCut(T1, EXPERIENCE, 12), 2)}℃（${marginCutPercent(T1, 12)}）`, `6 時間先は ${signed(-marginCut(T2, EXPERIENCE, 6), 2)}℃、変圧器 1 は ${signed(-marginCut(T1, EXPERIENCE, 6), 2)}℃`]);
  detail(5.04, [`午後は経験則 ${fixed(at(T2.afternoon.margin_at_same_coverage[EXPERIENCE], 12))}℃ → 予測 ${fixed(at(T2.afternoon.margin_at_same_coverage[FORECAST], 12))}℃`, `95% 区間は ${signedInterval(T2.afternoon.margin_difference_interval, 12)}`, `変圧器 1 は ${signed(-afternoonCut(T1, 12), 2)}℃（${signedInterval(T1.afternoon.margin_difference_interval, 12)}）`, "どちらも差があるとは言えない"]);
  detail(9.18, [`経験則 ${fixed(at(T2.upper_margin[EXPERIENCE], 12))}℃ → 使い分け ${fixed(at(T2.hourly_rule_in_afternoon_margin, 12))}℃`, `95% 区間は ${signedInterval(T2.hourly_rule_in_afternoon_difference_interval, 12)}`, `年平均の被覆率は ${percent(at(T2.hourly_rule_in_afternoon_coverage, 12))}（経験則 ${percent(at(T2.upper_coverage[EXPERIENCE], 12))}）`, "変圧器 1 は午後も予測（7〜9 月は注意）"]);
  text(slide, [
    { text: "比べ方：", options: { bold: true, color: COLOR.navy } },
    { text: `実測がその値以下に収まる割合（被覆率）が 95% になる「上側の見積もり」を作り、実測をどれだけ上回るか（取っている余裕）の平均を比べた。経験則は「今の油温＋時刻ごとの過去の上がり幅の 95% 点」で近似した。2017-07〜2018-06 の 12 か月を、毎月、その月より前のデータだけで学び直して検証した。2 台とも 1〜${provenUntil} 時間先は差の 95% 区間が 0 を含まない（11 ページ）。差は丸める前の値で計算。`, options: { breakLine: true } },
    { text: "注意：", options: { bold: true, color: COLOR.navy } },
    { text: `確かめたのは余裕（℃）までで、流せる負荷への換算はしていない。2 台とも、負荷を増やしたときの油温はこのモデルでは見積もれない恐れがある。変圧器 1 のデータには、有効電力が多いほどその後の油温が上がりにくい弱い相関（最も強い所で ${signed(correlation.active_power, 2)}）があり、負荷が天候の代わりになっている可能性がある。変圧器 2 は負荷の情報が予測の助けになっていない。` },
  ], { x: 0.6, y: 5.25, w: 12.1, h: 1.6, fontSize: 13.5, color: COLOR.muted, paraSpaceAfter: 6 });
  slide.addNotes(`結論を先に示す。主な比較相手は、時刻ごとの経験則も使う運用。${provenUntil} 時間先まで、2 台とも差の 95% 区間が 0 を含まない。午後に揃え直すと差があるとは言えないこと、それを踏まえた当面の使い方、負荷への換算をしていないことも、同じページで伝える。`);
}

pres.addSection({ title: "背景と前提" });
{
  const slide = contentSlide("背景と問い", "背景と前提", "数時間先の油温が読めないと余裕を多めに取ることになり、\n流せるはずの負荷を流せない");
  card(slide, "today", 0.6, 2.05, 5.9, 4.5, COLOR.panel);
  text(slide, "今の負荷配分", { x: 0.95, y: 2.3, w: 5.2, h: 0.45, fontSize: 18, bold: true, color: COLOR.navy });
  const today = ["今の油温を見る", "経験則で温度上昇を見込む", "上がっても安全なように余裕を大きく取る", "能力が余っていても負荷を増やせない"];
  today.forEach((item, index) => {
    numberBadge(slide, index + 1, 0.95, 2.95 + index * 0.85, COLOR.gray);
    text(slide, item, { x: 1.55, y: 2.95 + index * 0.85, w: 4.7, h: 0.42, fontSize: 15, valign: "middle" });
  });
  card(slide, "question", 6.83, 2.05, 5.9, 4.5, COLOR.accentTint);
  text(slide, "PoC で確かめたこと", { x: 7.18, y: 2.3, w: 5.2, h: 0.45, fontSize: 18, bold: true, color: COLOR.accent });
  text(slide, "数時間先の油温を予測できれば、\n同じ安全度のまま、\n取っている余裕を何℃減らせるか", { x: 7.18, y: 3.0, w: 5.2, h: 1.4, fontSize: 20, bold: true, color: COLOR.ink });
  text(slide, `余裕を減らせれば、流せる負荷を増やし、設備を増やす時期を遅らせられると期待できる。この PoC で確かめたのは余裕の℃までで、負荷への換算は次の段階とした。数時間先の予測は当日の配分の見直しに、12〜24 時間先の予測は前日に立てる計画に使う想定で、余裕を減らせると言えるのは ${provenUntil} 時間先までである。`, { x: 7.18, y: 4.5, w: 5.2, h: 1.9, fontSize: 14, color: COLOR.muted });
  slide.addNotes("今の運用の構図。余裕の削減幅を価値の指標にした理由も合わせて説明する。");
}
{
  const slide = contentSlide("前提と仮定", "背景と前提", "予測する時刻までの負荷は計画値として使い、\nデータに無い情報は仮定を置いて検証した");
  const rows = [
    ["データ", "公開データ ETT（GitHub の zhouhaoyi/ETDataset）の ETTh1・ETTh2（変圧器 2 台、1 時間ごと、2016-07〜2018-06）。15 分ごとのデータは外れ値の確認だけに使った"],
    ["前提", "負荷は計画からほとんど外れずに流れるとみなし、予測する時刻までの実測の負荷を、計画値の代わりに入力に使う"],
    ["仮定 1", "負荷 6 列は三巻線変圧器の高圧・中圧・低圧の有効電力・無効電力。単位は不明"],
    ["仮定 2", "負の負荷は逆潮流（逆向きの電力）とみなし、そのまま使う。変圧器 1 は昼に多く、太陽光発電などと考えられる。変圧器 2 の低圧側は 2017-04-25 から昼夜とも負が続き、原因は分からない"],
    ["仮定 3", "油温の上限値は不明。しきい値の超過ではなく、同じ安全度で取る余裕の幅で価値を測る"],
    ["仮定 4", `安全度は 95% とする。運用の基準が分からないため本 PoC で置いた値で、評価期間の実測で 99% に揃えた参考値でも、${provenUntil} 時間先まで経験則より余裕が小さい`],
    ["仮定 5", "今のやり方は「今の油温＋過去の上がり幅の 95% 点」で近似する（時刻ごとに求める版を経験則とみなす）"],
    ["仮定 6", "穴埋めや止まった値は、運用ではデータの取り込みで取り除けるとみなす"],
  ];
  slide.addTable(
    rows.map(([label, body], index) => [
      { text: label, options: { bold: true, color: index < 2 ? COLOR.navy : COLOR.accent, fill: { color: index % 2 === 0 ? COLOR.panel : COLOR.white } } },
      { text: body, options: { color: COLOR.ink, fill: { color: index % 2 === 0 ? COLOR.panel : COLOR.white } } },
    ]),
    { x: 0.6, y: 2.0, w: 12.1, colW: [1.4, 10.7], fontSize: 14, rowH: 0.57, valign: "middle", border: { type: "none" }, margin: [0, 0.15, 0, 0.15], objectName: "assumptions" },
  );
  slide.addNotes("分からない所は仮定を置いた。結論はこれらの仮定の上に立つ。");
}

pres.addSection({ title: "データから分かったこと" });
{
  const slide = contentSlide("データから分かったこと ①", "データから分かったこと", `記録には穴埋めや計測の乱れが混ざっており、\n油温の ${maskedShare(T1)}〜${maskedShare(T2)} を欠損として除いた`);
  const hourly = (labels) => labels.map((label) => (label.endsWith(":00") ? String(Number(label.slice(0, 2))) : ""));
  lineChart(slide, { name: "glitch chart", x: 0.6, y: 1.95, w: 6.0, h: 3.0, title: `変圧器 ${glitchWindow.transformer}・${glitchWindow.date}：1 点だけ外れる → 除いた`, labels: hourly(glitchWindow.labels), series: [{ name: "油温", color: COLOR.accent, values: glitchWindow.values }], valTitle: "℃", catTitle: "時刻（時、15 分ごとの記録）", legend: false });
  lineChart(slide, { name: "dip chart", x: 6.73, y: 1.95, w: 6.0, h: 3.0, title: `変圧器 ${dipWindow.transformer}・${dipWindow.date}：ゆっくり戻る → 残した`, labels: hourly(dipWindow.labels), series: [{ name: "油温", color: COLOR.navy, values: dipWindow.values }], valTitle: "℃", catTitle: "時刻（時、15 分ごとの記録）", legend: false });
  const facts = [
    ["31 日の穴埋め", `31 日まである月の最終日（${T1.filled_days} 日・${T1.filled_hours} 時間）は、全ての列が 0 時の値のまま 1 日動かない`],
    ["止まった値と 1 点の外れ", `負荷センサーの値が何週間も止まる。油温が 1 点だけ ${fixed(glitchDrop, 1)}℃ 落ちて戻る動きは、油の熱の時定数からあり得ない。右の例も下がり方は油の動きとしては速すぎるが、1〜2 時間かけて戻るため、夕立などでセンサーが冷えた実測とみて残した`],
    ["除いた油温", `変圧器 1 で ${maskedShare(T1)}、変圧器 2 で ${maskedShare(T2)}。そのまま使うと、値が動かない区間で「今の油温が続く」とみなす予測が実際より良く見える`],
  ];
  facts.forEach(([label, body], index) => {
    const x = 0.6 + index * 4.14;
    text(slide, label, { x, y: 5.15, w: 3.9, h: 0.4, fontSize: 15, bold: true, color: COLOR.accent });
    text(slide, body, { x, y: 5.55, w: 3.8, h: 1.4, fontSize: 12.5, color: COLOR.ink });
  });
  slide.addNotes("左は計測の一瞬の乱れなので欠損にした。右は 30 分かけて下がり 1〜2 時間で戻る。夕立などでセンサーが冷えた可能性があり、実測とみて残した。");
}
{
  const slide = contentSlide("データから分かったこと ②", "データから分かったこと", "油温は午後に最も高く、負荷のピーク（夜）とずれており、\n外気温や日射の影響が大きいと考えられる");
  const hours = Array.from({ length: 24 }, (_, index) => `${index}`);
  [[T1, "変圧器 1", 0.6], [T2, "変圧器 2", 6.73]].forEach(([summary, label, x]) => {
    lineChart(slide, {
      name: `${label} profile`, x, y: 1.95, w: 6.0, h: 3.45,
      title: `${label}：時刻ごとの平均（標準化）`, labels: hours,
      series: [
        { name: "油温", color: COLOR.accent, values: summary.hourly_profile.OT },
        { name: "高圧側の有効電力（HUFL）", color: COLOR.navy, values: summary.hourly_profile.HUFL },
      ],
      catTitle: "時刻", valFormat: "0.0",
    });
  });
  card(slide, "insight", 0.6, 5.55, 12.13, 1.35, COLOR.panel);
  text(slide, [
    { text: `油温のピークは ${Math.min(...otPeaks)}〜${Math.max(...otPeaks)} 時、負荷のピークは変圧器 1 で ${T1.peak_hour.HUFL} 時、変圧器 2 で ${T2.peak_hour.HUFL} 時。`, options: { bold: true } },
    { text: `季節と時刻の影響を除くと、変圧器 1 の油温の変化と、予測する時刻までの有効電力の相関は、最も強い所でも ${signed(correlation.active_power, 2)}（中圧側、24 時間先）。有効電力が多いほど油温が下がる向きで、晴れて逆潮流が増える日に気温も上がるためと考えられる。皮相電力は逆の向きで最大 ${signed(correlation.apparent_power, 2)}（中圧側、8 時間先）。変圧器 2 はほぼ 0 で、線形の効果は 2 台とも小さい。` },
  ], { x: 0.85, y: 5.55, w: 11.65, h: 1.35, fontSize: 14, valign: "middle" });
  slide.addNotes(`変圧器 1 の負荷は正午前後に負になる（逆潮流）。油温の日周期は外気温や日射に引っ張られていると考えられるが、どちらもデータに無いので直接は確かめられない。相関の出典は ${correlation.source}。`);
}
{
  const slide = contentSlide("データから分かったこと ③", "データから分かったこと", "変圧器 1 は 2 年目に油温の水準が下がっており、\n水準ではなく変化を予測する必要がある");
  lineChart(slide, {
    name: "year over year", x: 0.6, y: 1.95, w: 7.6, h: 4.8,
    title: "変圧器 1：月ごとの平均油温", labels: MONTH_LABELS,
    series: [
      { name: "1 年目（2016-07〜2017-06）", color: COLOR.gray, values: T1.monthly_target.first_year },
      { name: "2 年目（2017-07〜2018-06）", color: COLOR.accent, values: T1.monthly_target.second_year },
    ],
    valTitle: "℃", valFormat: "0",
  });
  card(slide, "level shift", 8.55, 1.95, 4.18, 2.75, COLOR.accentTint);
  text(slide, `${rangeText(t1YearDrops)}℃`, { x: 8.85, y: 2.1, w: 3.7, h: 0.65, fontSize: 32, bold: true, color: COLOR.accent, valign: "middle" });
  text(slide, "変圧器 1 の 2 年目は、全ての月でこれだけ低い", { x: 8.85, y: 2.8, w: 3.65, h: 0.55, fontSize: 14 });
  text(slide, `原因はデータから分からない。皮相電力は 7〜9 月に ${percentRange(loadChange(LOAD_FELL_MONTHS).map(Math.abs))} 減ったが、12〜6 月は ${percentRange(loadChange(LOAD_ROSE_MONTHS))} 増えても油温は低く、負荷だけでは説明できない。センサーや冷却設備の変更が無かったか確認したい`, { x: 8.85, y: 3.45, w: 3.65, h: 1.15, fontSize: 12, color: COLOR.muted });
  card(slide, "response", 8.55, 4.9, 4.18, 1.85, COLOR.panel);
  text(slide, "予測での対策", { x: 8.85, y: 5.05, w: 3.7, h: 0.4, fontSize: 15, bold: true, color: COLOR.navy });
  text(slide, "今の油温からの変化量を予測し、過去の油温も今との差で入れ、毎月学び直す", { x: 8.85, y: 5.45, w: 3.65, h: 0.75, fontSize: 13 });
  text(slide, `変圧器 2 の同じ月の差は ±${fixed(Math.max(...t2YearDiffs.map(Math.abs)), 1)}℃ 以内`, { x: 8.85, y: 6.25, w: 3.7, h: 0.35, fontSize: 12, color: COLOR.muted });
  slide.addNotes(`過去の油温を水準のまま入れると、前の年の水準に戻る動きを覚えて冬に +${fixed(winterBias.value)}℃ の偏りが出た（${winterBias.source}）。`);
}

pres.addSection({ title: "アプローチ" });
{
  const slide = contentSlide("アプローチ", "アプローチ", "水準のずれと強い日周期に合わせて油温の変化量を予測し、\n少ないデータで何度も学び直せる LightGBM を選んだ");
  const steps = [
    ["データを整える", "穴埋め・止まった値・1 点の外れを欠損にする", "そのまま使うと、基準の予測が実際より良く見えるため"],
    ["特徴量を作る", "今の油温との差、時刻、過去の負荷、予測する時刻までの計画負荷（平均・最大・その時刻）、皮相電力", "発熱は有効電力と無効電力の両方で決まるため"],
    ["予測する", "1〜24 時間先のそれぞれで LightGBM を学習し、変化量の中央値と 95% 点を出す", "2 年分と少ないデータで、毎月学び直すため。物理の熱モデルは定格と外気温が無く見送り、深層学習とは未比較"],
    ["検証する", "2017-07〜2018-06 を月ごとに、それより前のデータだけで学び直して予測する", "ETT を使う論文でよく使う分割（12・4・4 か月）では、テストが冬だけになるため"],
  ];
  steps.forEach(([title, body, reason], index) => {
    const x = 0.6 + index * 3.1;
    card(slide, `step ${index + 1}`, x, 1.95, 2.85, 3.35, index === 2 ? COLOR.accentTint : COLOR.panel);
    numberBadge(slide, index + 1, x + 0.22, 2.12, index === 2 ? COLOR.accent : COLOR.navy);
    text(slide, title, { x: x + 0.75, y: 2.14, w: 2.0, h: 0.4, fontSize: 16, bold: true, color: COLOR.navy, valign: "middle" });
    text(slide, body, { x: x + 0.22, y: 2.7, w: 2.45, h: 1.3, fontSize: 13 });
    text(slide, [{ text: "理由：", options: { bold: true, color: COLOR.accent } }, { text: reason }], { x: x + 0.22, y: 4.08, w: 2.45, h: 1.15, fontSize: 12, color: COLOR.muted });
    if (index < steps.length - 1) {
      slide.addShape(pres.shapes.CHEVRON, { x: x + 2.92, y: 3.5, w: 0.14, h: 0.3, fill: { color: COLOR.gray }, line: { color: COLOR.gray }, objectName: `arrow ${index + 1}` });
    }
  });
  text(slide, "比べる相手と揃え方", { x: 0.6, y: 5.5, w: 12.1, h: 0.35, fontSize: 15, bold: true, color: COLOR.navy });
  const baselines = [
    ["点予測", "今の油温が続く ／ 前日同時刻の油温 ／ 今の油温＋時刻ごとの変化の中央値（経験則）"],
    ["95% の上側", "今の油温＋一定の余裕 ／ 今の油温＋時刻ごとの余裕（経験則）"],
    ["安全度の揃え方", "評価する月より前の 60 日で補正量を決め、どの手法も年平均の被覆率を 95% 前後にする"],
  ];
  baselines.forEach(([label, body], index) => {
    text(slide, label, { x: 0.6 + index * 4.14, y: 5.88, w: 3.9, h: 0.35, fontSize: 13, bold: true, color: COLOR.accent });
    text(slide, body, { x: 0.6 + index * 4.14, y: 6.22, w: 3.85, h: 0.7, fontSize: 12.5 });
  });
  slide.addNotes("物理の熱モデル（IEC 60076-7）は、定格と外気温がデータに無いため見送った。設計判断は docs/adr に ADR として残している。計画負荷は、予測するときに分かる情報とみなす。");
}

pres.addSection({ title: "結果" });
{
  const slide = contentSlide("結果 ① 予測の精度", "結果", `時刻ごとの経験則と比べて、6 時間先の誤差は\n変圧器 1 で ${maeCutPercent(T1, 6)}%、変圧器 2 で ${maeCutPercent(T2, 6)}% 小さい`);
  const methods = [...POINT_BASELINES, "lightgbm_with_plan"];
  lineChart(slide, { name: "mae t1", x: 0.6, y: 1.95, w: 6.0, h: 3.85, title: "変圧器 1：平均絶対誤差（MAE）", labels: HORIZON_LABELS, series: methodSeries(T1.mae, methods), valTitle: "MAE（℃）", catTitle: "何時間先か" });
  lineChart(slide, { name: "mae t2", x: 6.73, y: 1.95, w: 6.0, h: 3.85, title: "変圧器 2：MAE（縦軸の範囲は左と違う）", labels: HORIZON_LABELS, series: methodSeries(T2.mae, methods), valTitle: "MAE（℃）", catTitle: "何時間先か" });
  text(slide, [
    { text: `差の 95% 区間（週単位の再標本化）で見て、変圧器 1 は ${t1WinsUntil} 時間先、変圧器 2 は ${t2WinsUntil} 時間先まで、3 つの基準のどれよりも誤差が小さい。`, options: { bold: true } },
    { text: `その先は前日同時刻と同じ程度（変圧器 2 の 24 時間先で ${fixed(at(T2.mae.lightgbm_with_plan, 24))}℃ 対 ${fixed(at(T2.mae.previous_day, 24))}℃）。油温が高い時刻（2 年間の実測の上位 10%）でも、変圧器 2 の 6 時間先は ${fixed(at(T2.high_temperature.mae.lightgbm_with_plan, 6))}℃ で、一番良い基準の ${fixed(hotBestBaseline)}℃ より小さい。変圧器 1 は 2 年目に油温が下がり、該当が ${T1.high_temperature.scored_hours} 時間だけで評価できない。` },
  ], { x: 0.6, y: 5.92, w: 12.1, h: 1.0, fontSize: 13.5 });
  slide.addNotes("一番良い基準とは、何時間先かごとに 3 つの基準のうち誤差が最も小さいもの。時刻ごとの経験則は、今の油温に、過去の同じ時刻の変化の中央値を足した予測。全ての手法が予測を出せる組だけで比べている。");
}
{
  const slide = contentSlide("結果 ② 負荷の効果", "結果", `負荷の情報を入れた改善は変圧器 1 でも最大 ${fixed(largestLoadGain)}℃ で、\n変圧器 2 では予測の助けになっていない`);
  [["変圧器 1", 0.6], ["変圧器 2", 6.73]].forEach(([label, x], index) => {
    lineChart(slide, {
      name: `${label} load effect`, x, y: 1.95, w: 6.0, h: 3.6,
      title: `${label}：負荷の列が無いモデルから下がった MAE`, labels: HORIZON_LABELS,
      series: [
        { name: "今と過去の負荷だけ追加", color: COLOR.navy, values: loadGains[index].lightgbm_without_plan },
        { name: "計画負荷も追加", color: COLOR.accent, values: loadGains[index].lightgbm_with_plan },
      ],
      valTitle: "下がった MAE（℃）", catTitle: "何時間先か", valFormat: "0.0", valMin: LOAD_AXIS.min, valMax: LOAD_AXIS.max, valStep: 0.1,
    });
  });
  const facts = [
    ["変圧器 1：小さいが効いている", `24 時間先の MAE は、負荷なし ${fixed(at(T1.mae.lightgbm_without_load, 24))}℃ → 今と過去の負荷を追加 ${fixed(at(T1.mae.lightgbm_without_plan, 24))}℃ → 計画負荷も追加 ${fixed(at(T1.mae.lightgbm_with_plan, 24))}℃。${LOAD_PROVEN_FROM} 時間先から先の全てで、差の 95% 区間が 0 を含まない`],
    ["変圧器 2：入れない方が良い", `${loadHurtsUntil} 時間先まで、負荷の列が無い方が誤差が小さく、差の 95% 区間も 0 を含まない（12 時間先で ${fixed(at(T2.mae.lightgbm_without_load, 12))}℃ 対 ${fixed(at(T2.mae.lightgbm_with_plan, 12))}℃）`],
    ["考えられる理由", `特徴量が ${deck.feature_counts.without_load} 列から ${deck.feature_counts.with_plan} 列に増え、少ないデータに合わせすぎた可能性がある。残る誤差は主に、データに無い外気温や日射によると考えられる`],
  ];
  facts.forEach(([label, body], index) => {
    const x = 0.6 + index * 4.14;
    text(slide, label, { x, y: 5.65, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: COLOR.accent });
    text(slide, body, { x, y: 6.0, w: 3.85, h: 0.95, fontSize: 12.5 });
  });
  slide.addNotes("0 より上なら、負荷の情報で誤差が下がったことを表す。比べたモデルは、負荷の列なし、今と過去の負荷だけ、計画負荷も入れたものの 3 つ。差の 95% 区間は、週を単位に再標本化して求めた。負荷の列を全て外した比較は、主な数字を決めた後に加えた分析で、主な数字は計画負荷ありのまま変えていない。");
}
{
  const slide = contentSlide("結果 ③ 運用上の価値", "結果", `年平均で同じ 95% の安全度なら、2 台とも ${provenUntil} 時間先まで\n経験則より余裕を減らせる`);
  const methods = ["persistence_upper", EXPERIENCE, FORECAST];
  lineChart(slide, { name: "margin t1", x: 0.6, y: 1.95, w: 6.0, h: 3.75, title: "変圧器 1：取っている余裕（上側 − 実測の平均）", labels: HORIZON_LABELS, series: methodSeries(T1.upper_margin, methods), valTitle: "余裕（℃）", catTitle: "何時間先か" });
  lineChart(slide, { name: "margin t2", x: 6.73, y: 1.95, w: 6.0, h: 3.75, title: "変圧器 2：取っている余裕（縦軸の範囲は左と違う）", labels: HORIZON_LABELS, series: methodSeries(T2.upper_margin, methods), valTitle: "余裕（℃）", catTitle: "何時間先か" });
  text(slide, [
    { text: `12 時間先で、変圧器 2 は ${fixed(marginCut(T2, EXPERIENCE, 12))}℃、変圧器 1 は ${fixed(marginCut(T1, EXPERIENCE, 12))}℃ 減らせる`, options: { bold: true } },
    { text: `（差の 95% 区間は ${cutInterval(T2.margin_difference_interval, 12)} と ${cutInterval(T1.margin_difference_interval, 12)}）。6 時間先は ${fixed(marginCut(T2, EXPERIENCE, 6))}℃ と ${fixed(marginCut(T1, EXPERIENCE, 6))}℃、3 時間先は ${fixed(marginCut(T2, EXPERIENCE, 3))}℃ と ${fixed(marginCut(T1, EXPERIENCE, 3))}℃ 減る。変圧器 2 の ${provenUntil + 1} 時間先から先と変圧器 1 の ${unprovenT1[0]} 時間先は、区間が 0 を含むため差があるとは言えない。この境目は区間の求め方で動くため、${provenUntil} 時間は目安とみる。` },
    { text: `被覆率はどの手法・どの時間も ${percent(Math.min(...allCoverages))}〜${percent(Math.max(...allCoverages))} で、予測は全ての時間で経験則を下回らない。評価期間の実測で 99% ちょうどに揃えた参考値でも、12 時間先は変圧器 2 で ${fixed(stricterCut(T2, 12))}℃、変圧器 1 で ${fixed(stricterCut(T1, 12))}℃ 小さい。予測は 2 台とも計画負荷ありのモデルで、比べる前に決めていたため変えていない。負荷なしのモデルの余裕は確かめていない。` },
  ], { x: 0.6, y: 5.77, w: 12.1, h: 1.2, fontSize: 13.5 });
  slide.addNotes("余裕が小さいほど、同じ安全度のまま流せる負荷が増えると期待できる。差の 95% 区間は週を単位に再標本化して求めた。2 週間を単位にすると、2 台とも差があると言える範囲は少し短くなる（ADR 0004）。99% の比較は、どの手法も実際の被覆率がちょうど 99% になるように評価期間の実測でずらした値で、運用で得られる値ではない。");
}
{
  const slide = contentSlide("結果 ④ 午後の安全度", "結果", "変圧器 2 の午後と、変圧器 1 の 7〜9 月の午後は予測の上側が足りず、\n午後だけで揃え直すと 12 時間先は 2 台とも経験則と差があるとは言えない");
  const ruleAndForecast = (values) => [
    { name: "経験則", color: SERIES[EXPERIENCE].color, values: values[EXPERIENCE] },
    { name: "予測", color: SERIES[FORECAST].color, values: values[FORECAST] },
  ];
  const coveragePercent = Object.fromEntries([EXPERIENCE, FORECAST].map((method) => [method, T2.afternoon.upper_coverage[method].map((value) => value * 100)]));
  lineChart(slide, { name: "afternoon coverage", x: 0.6, y: 1.95, w: 6.0, h: 3.0, title: "変圧器 2・12〜17 時を予測：被覆率（目標 95%）", labels: HORIZON_LABELS, series: ruleAndForecast(coveragePercent), valTitle: "被覆率（%）", catTitle: "何時間先か", valFormat: "0", valMin: 85, valMax: 100, valStep: 5 });
  lineChart(slide, { name: "afternoon margin", x: 6.73, y: 1.95, w: 6.0, h: 3.0, title: "変圧器 2・同じ時間帯：95% に揃えた余裕（参考）", labels: HORIZON_LABELS, series: ruleAndForecast(T2.afternoon.margin_at_same_coverage), valTitle: "余裕（℃）", catTitle: "何時間先か" });
  const facts = [
    ["何が起きているか", `変圧器 2 の被覆率は 6 時間先で ${percent(at(T2.afternoon.upper_coverage[FORECAST], 6))}（経験則 ${percent(at(T2.afternoon.upper_coverage[EXPERIENCE], 6))}）で、12 月と 3〜4 月は ${percentRange(t2ShortCoverage)}。変圧器 1 も、午後の年平均は 95% を満たすが、7〜9 月は 3・5 時間先と 7 時間先から先で足りない（12 時間先で ${percentRange(t1ShortCoverage)}）。補正量が時刻にも季節にも合っていないためと考えられる`],
    ["利点はどれだけ残るか", `午後の実測で揃え直した 12 時間先の差は、変圧器 2 で ${signed(-afternoonCut(T2, 12), 2)}℃（95% 区間 ${signedInterval(T2.afternoon.margin_difference_interval, 12)}）、変圧器 1 で ${signed(-afternoonCut(T1, 12), 2)}℃（${signedInterval(T1.afternoon.margin_difference_interval, 12)}）。変圧器 2 は 6 時間先で ${signed(-afternoonCut(T2, 6), 2)}℃ 残るが、7 時間先と 12〜23 時間先は差があると言えない`],
    ["当面の使い方（配分を変えない試行で）", `2 台とも ${provenUntil} 時間先まで予測を使い、変圧器 2 は予測する時刻が午後なら経験則にする。変圧器 2 の 12 時間先の余裕は、全時刻の平均で ${fixed(switchedCut(T2, 12))}℃ 減る（95% 区間 ${cutInterval(T2.hourly_rule_in_afternoon_difference_interval, 12)}）。被覆率は 3〜4 月の午後で ${percentRange(t2RuleShortCoverage)}（6 時間先）、9〜11 時を予測する 1〜${MORNING_SHORT_UNTIL} 時間先で ${percentRange(t2MorningShort)} と足りない。変圧器 1 は 7〜9 月の午後に注意`],
  ];
  facts.forEach(([label, body], index) => {
    const x = 0.6 + index * 4.14;
    text(slide, label, { x, y: 5.05, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: COLOR.accent });
    text(slide, body, { x, y: 5.39, w: 3.85, h: 1.58, fontSize: 12.5 });
  });
  slide.addNotes("負荷を増やしたい判断で最も大事な時間帯なので、年平均とは別に示す。時間帯は全て、予測を出す時刻ではなく、予測する時刻で分けている。揃え直した余裕は、評価期間の午後の実測を使って被覆率がちょうど 95% になるように上側をずらした参考値で、運用で得られる値ではない。変圧器 2 で 20 時間先から先は、予測を使っても減るとは言えないので経験則のままにする。変圧器 1 の午後は、6 時間先なら 7〜9 月もほぼ 95% を満たす。");
}

pres.addSection({ title: "考察と今後" });
{
  const slide = contentSlide("工夫した点と設計判断", "考察と今後", "精度を上げ、公平に比べるために、\nデータ・学習・比べ方の 6 か所で手を打った");
  const items = [
    ["壊れた値を除く", "穴埋めや止まった値を残すと、値が動かない区間で「今の油温が続く」とみなす予測が必ず当たり、基準を良く見せてしまう"],
    ["水準ではなく差で入れる", `過去の油温を水準のまま入れると、前の年の水準に戻る動きを覚え、変圧器 1 の冬に +${fixed(winterBias.value)}℃ の偏りが出た`],
    ["何時間先かごとに学習する", `1 つにまとめると直近で基準に負けた。評価期間より前の 6 か月で比べ、変圧器 2 の 1 時間先の MAE は ${fixed(designMae.pooled)} → ${fixed(designMae.per_horizon)}℃（今の油温が続くは ${fixed(designMae.persistence)}℃）。12 時間先から先はほぼ同じ`],
    ["予測に未来の油温を使わない", "学習には評価する月より前だけを渡す。未来の油温を書き換えても予測が変わらないことをテストで確かめた。例外は欠損の判定で、後の値も使う（14 ページ）"],
    ["安全度を揃えて比べる", "揃えないと、余裕が小さいのが精度のおかげか、安全度を下げたせいか分からない。評価する月より前の 60 日で、全ての手法に同じ補正をかけた"],
    ["差のばらつきを示す", "年平均の余裕の差に、週を単位に再標本化した 95% 区間を付けた。区間が 0 を含まない時間までを「経験則より減らせる」と書いた"],
  ];
  items.forEach(([title, body], index) => {
    const x = 0.6 + (index % 3) * 4.14;
    const y = 2.0 + Math.floor(index / 3) * 2.45;
    card(slide, `idea ${index + 1}`, x, y, 3.85, 2.25, COLOR.panel);
    numberBadge(slide, index + 1, x + 0.22, y + 0.2);
    text(slide, title, { x: x + 0.75, y: y + 0.21, w: 3.0, h: 0.4, fontSize: 15, bold: true, color: COLOR.navy, valign: "middle" });
    text(slide, body, { x: x + 0.22, y: y + 0.78, w: 3.42, h: 1.4, fontSize: 12.5 });
  });
  slide.addNotes("どの判断も docs/adr に ADR として、比べた案と選んだ理由を残している。");
}
{
  const slide = contentSlide("現時点の限界", "考察と今後", "外気温が無いことと、午後に予測の上側が足りないことが、\n現時点の主な限界である");
  const limits = [
    ["外気温・日射がデータに無い", "日ごとの天候の違いを入力に持てない。残る誤差の主な原因と考えられるが、気象データを加えて確かめる必要がある"],
    ["午後の上側が足りない", `補正量が時刻にも季節にも合っていない。変圧器 2 は午後の年平均でも足りず（6 時間先で ${percent(at(T2.afternoon.upper_coverage[FORECAST], 6))}）、6 時間先では 12 月と 3〜4 月の不足が大きい（この 3 か月は経験則も 95% に届かない）。変圧器 1 は 7〜9 月に、3・5 時間先と 7 時間先から先で足りない`],
    ["余裕を負荷に換算できていない", "油温の上限値と定格が分からない。2 台とも、負荷を増やしたときの油温は見積もれない恐れがある。変圧器 1 は負荷が天候の代わりになっている可能性があり、変圧器 2 は負荷の情報が予測の助けになっていない"],
    ["検証の範囲が狭い", "確かめたのは公開データの変圧器 2 台・2 年分だけ。評価期間の前の 2017-01〜06 は過去が 1 年分に満たず、変圧器 1 は 1〜24 時間先の全て、変圧器 2 は一部で経験則より余裕が広かった。1 年分たまるまでは減らせるとは限らない。1 時間より細かいピークは扱わない"],
    ["数字はやや良く出ている恐れがある", "特徴量・補正・モデルの組み方は、評価期間の結果も見て直した。ハイパーパラメータは固定し、調整していない"],
    ["欠損の判定に後の値を使っている", "運用の取り込みで同じように除けなければ、精度は評価より落ちる。0 のまま止まったセンサーは、本当の 0 と区別できず残る"],
  ];
  limits.forEach(([title, body], index) => {
    const y = 1.95 + index * 0.83;
    numberBadge(slide, index + 1, 0.6, y + 0.17, COLOR.navy);
    text(slide, title, { x: 1.25, y, w: 3.7, h: 0.76, fontSize: 15, bold: true, color: COLOR.navy, valign: "middle" });
    text(slide, body, { x: 5.0, y, w: 7.7, h: 0.76, fontSize: 13, valign: "middle" });
  });
  slide.addNotes("限界はそのまま今後の改善方針につながる。評価期間の結果も見て直したのは、過去の油温を差で入れること、補正の後に学び直さないこと、何時間先かごとにモデルを分けること。モデルの組み方は、評価期間より前の 6 か月の比較で決めた（ADR 0003、0010）。2017-01〜06 の余裕の比較も ADR 0010 にある。");
}
{
  const slide = contentSlide("今後の改善方針", "考察と今後", "気象データと、時刻と季節に合わせた補正を加え、\n運用と並べた試行で価値を確かめたい");
  const phases = [
    ["すぐに", COLOR.accent, ["気象データ（外気温・日射）を加える。ETT は設置場所が公開されていないので、場所の分かる変圧器で、実測の気象と予報の両方を試す", "上側の見積もりを、時刻と季節に合わせて補正する", "変圧器 2 は、負荷の列を外した形と絞った形でも余裕を比べる", "ハイパーパラメータを評価期間より前のデータで調整する"]],
    ["次に", COLOR.navy, ["運用と並べて予測を出す試行（実際の配分は変えない）", "油温の上限値と定格から、減らせる余裕を負荷（MW）に換算する", "変圧器 1 の水準低下の原因を確認する", "深層学習と同じ検証で比べる"]],
    ["その先", COLOR.muted, ["物理の熱モデル（IEC 60076-7）と組み合わせ、経験の無い負荷でも予測できるようにする", "予測を負荷配分の計画に組み込み、余裕を時刻ごとに決める"]],
  ];
  phases.forEach(([title, color, items], index) => {
    const x = 0.6 + index * 4.14;
    card(slide, `phase ${index + 1}`, x, 1.95, 3.85, 3.65, COLOR.panel);
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.25, y: 2.15, w: 1.5, h: 0.45, rectRadius: 0.1, fill: { color }, line: { color }, objectName: `phase label ${index + 1}` });
    text(slide, title, { x: x + 0.25, y: 2.15, w: 1.5, h: 0.45, fontSize: 15, bold: true, color: COLOR.white, align: "center", valign: "middle" });
    text(slide, items.map((item, itemIndex) => ({ text: item, options: { bullet: { indent: 12 }, breakLine: itemIndex < items.length - 1 } })), { x: x + 0.25, y: 2.8, w: 3.4, h: 2.7, fontSize: 13, paraSpaceAfter: 7 });
  });
  card(slide, "first step", 0.6, 5.8, 12.13, 1.05, COLOR.accentTint);
  text(slide, [
    { text: "最初の一歩：", options: { bold: true, color: COLOR.accent } },
    { text: "設置場所の分かる変圧器のデータを 2 年分（学習用の 1 年分と検証用の 1 年分）用意し、気象データを加えて同じ手順で検証して、午後も含めて減らせる余裕が広がるかを確かめる。" },
  ], { x: 0.9, y: 5.8, w: 11.5, h: 1.05, fontSize: 15, valign: "middle" });
  slide.addNotes("気象データを使う場合は出典を明記する。まずは運用を変えない並行の試行で、予測と実際の油温を比べたい。");
}

pres.addSection({ title: "付録" });
{
  const slide = contentSlide("付録", "付録", "表の 1〜12 時間先では、2 台とも誤差は基準より小さく、\n余裕は経験則より小さい");
  const horizons = [1, 3, 6, 12, 24];
  const header = ["何時間先か", ...horizons.map(String)].map((value, index) => ({ text: value, options: { bold: true, color: COLOR.white, fill: { color: COLOR.navy }, align: index === 0 ? "left" : "right" } }));
  const row = (label, values, highlighted = false) => [
    { text: label, options: { bold: highlighted, fill: { color: highlighted ? COLOR.accentTint : COLOR.white } } },
    ...horizons.map((h) => ({ text: fixed(at(values, h)), options: { align: "right", bold: highlighted, fill: { color: highlighted ? COLOR.accentTint : COLOR.white } } })),
  ];
  const rows = [
    header,
    ...[["変圧器 1", T1], ["変圧器 2", T2]].flatMap(([label, summary]) => [
      row(`${label} MAE：今の油温が続く`, summary.mae.persistence),
      row(`${label} MAE：前日同時刻`, summary.mae.previous_day),
      row(`${label} MAE：時刻ごとの経験則`, summary.mae[EXPERIENCE_POINT]),
      row(`${label} MAE：LightGBM（計画負荷あり）`, summary.mae.lightgbm_with_plan, true),
    ]),
    ...[["変圧器 1", T1], ["変圧器 2", T2]].flatMap(([label, summary]) => [
      row(`${label} 余裕：時刻ごとの経験則`, summary.upper_margin[EXPERIENCE]),
      row(`${label} 余裕：LightGBM`, summary.upper_margin[FORECAST], true),
    ]),
  ];
  slide.addTable(rows, { x: 0.6, y: 1.95, w: 8.2, colW: [4.2, 0.8, 0.8, 0.8, 0.8, 0.8], fontSize: 12, rowH: 0.35, color: COLOR.ink, border: { type: "solid", pt: 0.5, color: COLOR.grid }, valign: "middle", objectName: "results table" });
  text(slide, `単位は℃。12 時間先の被覆率（経験則 → LightGBM）：${[["変圧器 1", T1], ["変圧器 2", T2]].map(([label, summary]) => `${label} ${percent(at(summary.upper_coverage[EXPERIENCE], 12))} → ${percent(at(summary.upper_coverage[FORECAST], 12))}`).join("、")}`, { x: 0.6, y: 6.55, w: 8.2, h: 0.3, fontSize: 11, color: COLOR.muted, align: "right" });
  card(slide, "reproduce", 9.1, 1.95, 3.63, 4.8, COLOR.panel);
  text(slide, "再現の手順", { x: 9.35, y: 2.15, w: 3.2, h: 0.4, fontSize: 15, bold: true, color: COLOR.navy });
  const steps = [
    "ETT の CSV を data/ に置く",
    "uv sync",
    "uv run python -m ett_forecast.report\n--data-dir data --output-dir results",
    "uv run python -m ett_forecast.slide_data",
    "npm install --prefix slides",
    "npm run build --prefix slides",
    "npm run pdf --prefix slides",
  ];
  text(slide, steps.map((step, index) => ({ text: `${index + 1}. ${step}`, options: { breakLine: index < steps.length - 1 } })), { x: 9.35, y: 2.65, w: 3.2, h: 2.9, fontSize: 10, paraSpaceAfter: 4, color: COLOR.ink });
  text(slide, "詳しい手順は README.md、設計判断は docs/adr/、EDA は notebooks/01_eda.ipynb", { x: 9.35, y: 5.65, w: 3.2, h: 1.0, fontSize: 12, color: COLOR.muted });
  slide.addNotes("グラフと表の数字は全て slides/deck_data.json から読み込んでいる。");
}

pres.writeFile({ fileName: OUTPUT }).then(() => console.log(`wrote ${OUTPUT}`));
