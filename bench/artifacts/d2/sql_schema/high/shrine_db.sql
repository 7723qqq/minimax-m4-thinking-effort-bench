-- 博丽神社参拜与祈愿管理系统 —— SQLite 3 数据库定义与种子数据
-- 执行方式: sqlite3 shrine.db < shrine_db.sql

PRAGMA foreign_keys = ON;

-- ============================================================
-- 表结构
-- ============================================================

-- 1. 参拜者
CREATE TABLE visitors (
    id               INTEGER PRIMARY KEY,
    name             TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    first_visit_date TEXT    NOT NULL
                     CHECK (first_visit_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')
);

-- 2. 祈愿
CREATE TABLE wishes (
    id         INTEGER PRIMARY KEY,
    visitor_id INTEGER NOT NULL REFERENCES visitors(id) ON DELETE RESTRICT ON UPDATE CASCADE,
    type       TEXT    NOT NULL CHECK (type IN ('绘马', '御神签', '祈愿铃', '其他')),
    content    TEXT    NOT NULL CHECK (length(trim(content)) > 0),
    date       TEXT    NOT NULL
               CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')
);

-- 3. 绘马（与祈愿一对一）
CREATE TABLE ema (
    id         INTEGER PRIMARY KEY,
    wish_id    INTEGER NOT NULL UNIQUE REFERENCES wishes(id) ON DELETE CASCADE ON UPDATE CASCADE,
    is_hung    INTEGER NOT NULL DEFAULT 0 CHECK (is_hung IN (0, 1)),
    hung_date  TEXT    CHECK (hung_date IS NULL
                             OR hung_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    CHECK ((is_hung = 1 AND hung_date IS NOT NULL) OR (is_hung = 0 AND hung_date IS NULL))
);

-- 4. 御神签（与祈愿一对一）
CREATE TABLE omikuji (
    id             INTEGER PRIMARY KEY,
    wish_id        INTEGER NOT NULL UNIQUE REFERENCES wishes(id) ON DELETE CASCADE ON UPDATE CASCADE,
    rank           TEXT    NOT NULL CHECK (rank IN ('大吉', '吉', '中吉', '小吉', '凶')),
    is_collected   INTEGER NOT NULL DEFAULT 0 CHECK (is_collected IN (0, 1)),
    collected_date TEXT    CHECK (collected_date IS NULL
                                 OR collected_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    CHECK ((is_collected = 1 AND collected_date IS NOT NULL)
           OR (is_collected = 0 AND collected_date IS NULL))
);

-- 5. 神社活动
CREATE TABLE events (
    id         INTEGER PRIMARY KEY,
    name       TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    date       TEXT    NOT NULL
               CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    visitor_id INTEGER NOT NULL REFERENCES visitors(id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================
-- 索引：所有外键列 + wishes(date)
-- ============================================================

CREATE INDEX idx_wishes_visitor_id  ON wishes(visitor_id);
CREATE INDEX idx_wishes_date        ON wishes(date);
CREATE INDEX idx_ema_wish_id        ON ema(wish_id);
CREATE INDEX idx_omikuji_wish_id    ON omikuji(wish_id);
CREATE INDEX idx_events_visitor_id  ON events(visitor_id);

-- ============================================================
-- 种子数据
-- ============================================================

-- 参拜者（20 名）
INSERT INTO visitors (id, name, first_visit_date) VALUES
(1,  '博丽灵梦', '2026-01-03'),
(2,  '雾雨魔理沙', '2026-01-03'),
(3,  '十六夜咲夜', '2026-01-11'),
(4,  '魂魄妖梦', '2026-01-18'),
(5,  '帕秋莉·诺蕾姬', '2026-02-02'),
(6,  '爱丽丝·玛格特洛依德', '2026-02-14'),
(7,  '蕾米莉亚·斯卡蕾特', '2026-02-20'),
(8,  '芙兰朵露·斯卡蕾特', '2026-03-01'),
(9,  '八云紫', '2026-03-07'),
(10, '西行寺幽幽子', '2026-03-15'),
(11, '小野小町', '2026-03-29'),
(12, '四季映姬·亚玛萨那度', '2026-04-05'),
(13, '射命丸文', '2026-04-19'),
(14, '森近铃奈', '2026-05-02'),
(15, '键山雏', '2026-05-16'),
(16, '河城荷取', '2026-06-07'),
(17, '犬走椛', '2026-06-21'),
(18, '东风谷早苗', '2026-07-12'),
(19, '宫古芳香', '2026-08-09'),
(20, '茨木华扇', '2026-09-06');

-- 祈愿（30 条，日期分布在 2026-01 ~ 2026-10）
INSERT INTO wishes (id, visitor_id, type, content, date) VALUES
(1,  1,  '绘马',   '愿新的一年神社香火鼎盛，大家平安顺遂', '2026-01-03'),
(2,  2,  '御神签', '求签问今年魔导研究能否顺利', '2026-01-03'),
(3,  3,  '绘马',   '愿红魔馆的女仆们今年少受些责罚', '2026-01-11'),
(4,  4,  '祈愿铃', '愿剑术精进，白楼剑不再蒙尘', '2026-01-18'),
(5,  5,  '御神签', '问今年能否读完图书馆新到的魔导书', '2026-02-02'),
(6,  6,  '绘马',   '愿人偶们今年都能交到新朋友', '2026-02-14'),
(7,  7,  '御神签', '问红雾异变是否会再度降临', '2026-02-20'),
(8,  8,  '祈愿铃', '愿能一直待在姐姐大人身边', '2026-03-01'),
(9,  9,  '绘马',   '愿幻想乡的境界今年安稳无波', '2026-03-07'),
(10, 10, '御神签', '求签问樱花何时再开', '2026-03-15'),
(11, 11, '其他',   '奉纳一束彼岸花，纪念故人', '2026-03-29'),
(12, 12, '绘马',   '愿审判公正，善恶有报', '2026-04-05'),
(13, 13, '御神签', '问今年能否抢到独家新闻', '2026-04-19'),
(14, 14, '祈愿铃', '愿店里的古董生意兴隆', '2026-05-02'),
(15, 15, '绘马',   '愿厄运散去，收集到更多护身符', '2026-05-16'),
(16, 16, '御神签', '问今年能否造出理想的外骨骼', '2026-06-07'),
(17, 17, '祈愿铃', '愿山中巡逻一切平安', '2026-06-21'),
(18, 18, '绘马',   '愿守矢神社的风调雨顺，五谷丰登', '2026-07-12'),
(19, 19, '御神签', '求签问今年的搬运工作是否顺利', '2026-08-09'),
(20, 20, '其他',   '奉纳清茶一盏，感念仙人的指引', '2026-09-06'),
(21, 1,  '绘马',   '愿今年的例大祭顺利举行', '2026-04-12'),
(22, 1,  '御神签', '求签问博丽巫女的修行是否有成', '2026-06-28'),
(23, 1,  '祈愿铃', '愿灵梦的招财猫今年多招些香油钱', '2026-08-15'),
(24, 1,  '其他',   '奉纳赛钱箱修缮费用若干', '2026-10-04'),
(25, 2,  '绘马',   '愿魔法之森今年不再迷路', '2026-03-22'),
(26, 2,  '御神签', '问扫帚飞行比赛能否夺冠', '2026-07-05'),
(27, 2,  '祈愿铃', '愿蘑菇供应充足', '2026-09-20'),
(28, 3,  '绘马',   '愿大小姐今年的心情一直晴朗', '2026-05-24'),
(29, 3,  '御神签', '求签问时停的能力是否该多用', '2026-10-11'),
(30, 14, '其他',   '奉纳旧挂轴一幅，祈愿生意兴隆', '2026-10-18');

-- 绘马（10 块，对应 10 条类型为“绘马”的祈愿）
INSERT INTO ema (id, wish_id, is_hung, hung_date) VALUES
(1,  1,  1, '2026-01-03'),
(2,  3,  1, '2026-01-11'),
(3,  6,  1, '2026-02-14'),
(4,  9,  1, '2026-03-08'),
(5,  12, 0, NULL),
(6,  15, 1, '2026-05-17'),
(7,  18, 1, '2026-07-12'),
(8,  21, 1, '2026-04-13'),
(9,  25, 0, NULL),
(10, 28, 0, NULL);

-- 御神签（10 支，对应 10 条类型为“御神签”的祈愿）
INSERT INTO omikuji (id, wish_id, rank, is_collected, collected_date) VALUES
(1,  2,  '中吉', 1, '2026-01-03'),
(2,  5,  '大吉', 1, '2026-02-02'),
(3,  7,  '凶',   0, NULL),
(4,  10, '吉',   1, '2026-03-15'),
(5,  13, '小吉', 1, '2026-04-19'),
(6,  16, '中吉', 0, NULL),
(7,  19, '大吉', 1, '2026-08-09'),
(8,  22, '吉',   1, '2026-06-28'),
(9,  26, '凶',   0, NULL),
(10, 29, '小吉', 1, '2026-10-11');

-- 神社活动（3 个，负责人指向参拜者）
INSERT INTO events (id, name, date, visitor_id) VALUES
(1, '博丽神社例大祭',       '2026-05-24', 1),
(2, '幻想乡祈愿铃祭',       '2026-08-15', 2),
(3, '秋季收获感谢祭',       '2026-10-18', 18);

-- ============================================================
-- 查询
-- ============================================================

-- Q1 统计每个月的祈愿数量（按 'YYYY-MM' 分组），按数量降序排列
SELECT substr(date, 1, 7) AS month,
       COUNT(*)           AS wish_count
FROM wishes
GROUP BY month
ORDER BY wish_count DESC, month;

-- Q2 祈愿数量最多的前 3 名参拜者：姓名与祈愿数量，按祈愿数量降序
SELECT v.name       AS visitor_name,
       COUNT(w.id)  AS wish_count
FROM visitors AS v
JOIN wishes AS w ON w.visitor_id = v.id
GROUP BY v.id, v.name
ORDER BY wish_count DESC, v.id
LIMIT 3;

-- Q3 所有尚未领取的御神签：签文等级与对应参拜者姓名
SELECT o.rank AS rank,
       v.name AS visitor_name
FROM omikuji AS o
JOIN wishes   AS w ON w.id = o.wish_id
JOIN visitors AS v ON v.id = w.visitor_id
WHERE o.is_collected = 0
ORDER BY o.id;
