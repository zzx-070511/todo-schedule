// 零外部依赖的农历与传统/公历节日计算模块（基于浏览器内置 Intl zh-CN-u-ca-chinese）

const LUNAR_DAYS = [
  "",
  "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
  "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
  "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
];

const LUNAR_MONTHS = {
  "1": "正月", "2": "二月", "3": "三月", "4": "四月", "5": "五月", "6": "六月",
  "7": "七月", "8": "八月", "9": "九月", "10": "十月", "11": "冬月", "12": "腊月",
};

const LUNAR_FESTIVALS = {
  "1-1": "春节",
  "1-15": "元宵",
  "2-2": "龙抬头",
  "5-5": "端午",
  "7-7": "七夕",
  "7-15": "中元",
  "8-15": "中秋",
  "9-9": "重阳",
  "12-8": "腊八",
  "12-23": "小年",
};

const SOLAR_FESTIVALS = {
  "01-01": "元旦",
  "02-14": "情人节",
  "03-08": "妇女节",
  "05-01": "劳动节",
  "05-04": "青年节",
  "06-01": "儿童节",
  "10-01": "国庆节",
  "12-24": "平安夜",
  "12-25": "圣诞节",
};

let chineseFormatter = null;
try {
  chineseFormatter = new Intl.DateTimeFormat("zh-CN-u-ca-chinese", {
    month: "numeric",
    day: "numeric",
  });
} catch {
  chineseFormatter = null;
}

function parseLunarParts(dateObj) {
  if (!chineseFormatter) return null;
  try {
    const parts = chineseFormatter.formatToParts(dateObj);
    const monthPart = parts.find((p) => p.type === "month")?.value || "";
    const dayPart = parts.find((p) => p.type === "day")?.value || "";
    const isLeap = monthPart.includes("闰") || monthPart.includes("bis");
    const monthNum = parseInt(monthPart.replace(/[^\d]/g, ""), 10);
    const dayNum = parseInt(dayPart.replace(/[^\d]/g, ""), 10);
    if (!Number.isFinite(monthNum) || !Number.isFinite(dayNum)) return null;
    const monthName = (isLeap ? "闰" : "") + (LUNAR_MONTHS[String(monthNum)] || `${monthNum}月`);
    return { monthNum, dayNum, isLeap, monthName, dayName: LUNAR_DAYS[dayNum] || `${dayNum}` };
  } catch {
    return null;
  }
}

export function getLunarInfo(dateStr) {
  const [y, m, d] = String(dateStr).split("-").map(Number);
  if (!y || !m || !d) return { shortText: "", fullText: "", isFestival: false };

  const dateObj = new Date(y, m - 1, d, 12, 0, 0);
  const current = parseLunarParts(dateObj);
  if (!current) return { shortText: "", fullText: "", isFestival: false };

  let festival = "";
  if (!current.isLeap) {
    festival = LUNAR_FESTIVALS[`${current.monthNum}-${current.dayNum}`] || "";
    // 判断除夕：明天是正月初一
    if (!festival && current.monthNum === 12 && current.dayNum >= 29) {
      const tomorrow = new Date(y, m - 1, d + 1, 12, 0, 0);
      const tParts = parseLunarParts(tomorrow);
      if (tParts && !tParts.isLeap && tParts.monthNum === 1 && tParts.dayNum === 1) {
        festival = "除夕";
      }
    }
  }

  const mmdd = `${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  const solarFest = SOLAR_FESTIVALS[mmdd] || "";

  let shortText = current.dayNum === 1 ? current.monthName : current.dayName;
  let isFestival = false;
  if (festival) {
    shortText = festival;
    isFestival = true;
  } else if (solarFest) {
    shortText = solarFest;
    isFestival = true;
  }

  return {
    shortText,
    fullText: `农历${current.monthName}${current.dayName}`,
    isFestival,
    festival: festival || solarFest,
  };
}
