-- ============================================================
-- 博丽神社参拜与祈愿管理系统 —— SQLite 3 数据库脚本
-- 用法：sqlite3 shrine.db < shrine_db.sql
-- ============================================================

-- 外键开关是「连接级」的：必须在建表和写入之前打开，
-- 之后每个新连接也都要再执行一次本行，外键约束才会真正生效。
PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- 1. 参拜者
-- ------------------------------------------------------------
CREATE TABLE visitors (
    id               INTEGER PRIMARY KEY,
    name             TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    first_visit_date TEXT    NOT NULL
                     CHECK (first_visit_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                            AND date(first_visit_date) IS first_visit_date)
);

-- ------------------------------------------------------------
-- 2. 祈愿
-- ------------------------------------------------------------
CREATE TABLE wishes (
    id         INTEGER PRIMARY KEY,
    visitor_id INTEGER NOT NULL REFERENCES visitors(id),
    type       TEXT    NOT NULL CHECK (type IN ('绘马', '御神签', '祈愿铃', '其他')),
    content    TEXT    NOT NULL CHECK (length(trim(content)) > 0),
    date       TEXT    NOT NULL
               CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                      AND date(date) IS date)
);

-- ------------------------------------------------------------
-- 3. 绘马（与祈愿一对一）
-- ------------------------------------------------------------
CREATE TABLE ema (
    id        INTEGER PRIMARY KEY,
    wish_id   INTEGER NOT NULL UNIQUE REFERENCES wishes(id),
    is_hung   INTEGER NOT NULL DEFAULT 0 CHECK (is_hung IN (0, 1)),
    hung_date TEXT,
    CHECK ((is_hung = 1 AND hung_date IS NOT NULL) OR (is_hung = 0 AND hung_date IS NULL)),
    CHECK (hung_date IS NULL
           OR (hung_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
               AND date(hung_date) IS hung_date))
);

-- ------------------------------------------------------------
-- 4. 御神签（与祈愿一对一）
-- ------------------------------------------------------------
CREATE TABLE omikuji (
    id           INTEGER PRIMARY KEY,
    wish_id      INTEGER NOT NULL UNIQUE REFERENCES wishes(id),
    rank         TEXT    NOT NULL CHECK (rank IN ('大吉', '吉', '中吉', '小吉', '凶')),
    is_claimed   INTEGER NOT NULL DEFAULT 0 CHECK (is_claimed IN (0, 1)),
    claimed_date TEXT,
    CHECK ((is_claimed = 1 AND claimed_date IS NOT NULL) OR (is_claimed = 0 AND claimed_date IS NULL)),
    CHECK (claimed_date IS NULL
           OR (claimed_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
               AND date(claimed_date) IS claimed_date))
);

-- ------------------------------------------------------------
-- 5. 神社活动
-- ------------------------------------------------------------
CREATE TABLE events (
    id           INTEGER PRIMARY KEY,
    name         TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    event_date   TEXT    NOT NULL
                 CHECK (event_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                        AND date(event_date) IS event_date),
    organizer_id INTEGER NOT NULL REFERENCES visitors(id)
);

-- ------------------------------------------------------------
-- 6. 索引：全部外键列 + 祈愿日期
--    ema/omikuji 的 wish_id 上还有 UNIQUE 约束自带的唯一索引，
--    这里再显式建一个，是为了让「每个外键列都有具名索引」一眼可查。
-- ------------------------------------------------------------
CREATE INDEX idx_wishes_visitor_id   ON wishes(visitor_id);
CREATE INDEX idx_ema_wish_id         ON ema(wish_id);
CREATE INDEX idx_omikuji_wish_id     ON omikuji(wish_id);
CREATE INDEX idx_events_organizer_id ON events(organizer_id);
CREATE INDEX idx_wishes_date         ON wishes(date);

-- ------------------------------------------------------------
-- 7. 触发器：跨表一致性（CHECK 约束无法引用其他表）
--    绘马只能挂在「绘马」类祈愿上，御神签只能挂在「御神签」类祈愿上；
--    祈愿一旦挂了绘马或御神签，就不能再改类型。
--    祈愿不存在时子查询返回 NULL，触发器不拦截，交给外键报错。
-- ------------------------------------------------------------
CREATE TRIGGER trg_ema_wish_type_insert
BEFORE INSERT ON ema
WHEN (SELECT type FROM wishes WHERE id = NEW.wish_id) <> '绘马'
BEGIN
    SELECT RAISE(ABORT, '绘马只能对应类型为「绘马」的祈愿');
END;

CREATE TRIGGER trg_ema_wish_type_update
BEFORE UPDATE OF wish_id ON ema
WHEN (SELECT type FROM wishes WHERE id = NEW.wish_id) <> '绘马'
BEGIN
    SELECT RAISE(ABORT, '绘马只能对应类型为「绘马」的祈愿');
END;

CREATE TRIGGER trg_omikuji_wish_type_insert
BEFORE INSERT ON omikuji
WHEN (SELECT type FROM wishes WHERE id = NEW.wish_id) <> '御神签'
BEGIN
    SELECT RAISE(ABORT, '御神签只能对应类型为「御神签」的祈愿');
END;

CREATE TRIGGER trg_omikuji_wish_type_update
BEFORE UPDATE OF wish_id ON omikuji
WHEN (SELECT type FROM wishes WHERE id = NEW.wish_id) <> '御神签'
BEGIN
    SELECT RAISE(ABORT, '御神签只能对应类型为「御神签」的祈愿');
END;

CREATE TRIGGER trg_wishes_type_update
BEFORE UPDATE OF type ON wishes
WHEN NEW.type <> OLD.type
     AND (EXISTS (SELECT 1 FROM ema     WHERE wish_id = OLD.id AND NEW.type <> '绘马')
          OR EXISTS (SELECT 1 FROM omikuji WHERE wish_id = OLD.id AND NEW.type <> '御神签'))
BEGIN
    SELECT RAISE(ABORT, '该祈愿已关联绘马或御神签，不能改变类型');
END;

-- ============================================================
-- 8. 种子数据（2026 年 1 月 ~ 10 月）
-- ============================================================
BEGIN TRANSACTION;

-- 24 名参拜者
INSERT INTO visitors (id, name, first_visit_date) VALUES
    (1,  '林晓雨', '2026-01-03'),
    (2,  '陈思远', '2026-01-05'),
    (3,  '王梓涵', '2026-01-10'),
    (4,  '李明哲', '2026-01-18'),
    (5,  '张雨桐', '2026-01-24'),
    (6,  '刘浩然', '2026-02-01'),
    (7,  '赵欣怡', '2026-02-07'),
    (8,  '黄俊杰', '2026-02-14'),
    (9,  '周诗琪', '2026-02-21'),
    (10, '吴宇轩', '2026-03-02'),
    (11, '徐嘉怡', '2026-03-08'),
    (12, '孙铭泽', '2026-03-15'),
    (13, '马语嫣', '2026-03-22'),
    (14, '朱天佑', '2026-04-04'),
    (15, '胡梦洁', '2026-04-12'),
    (16, '郭子豪', '2026-04-19'),
    (17, '何静怡', '2026-05-03'),
    (18, '高振宇', '2026-05-16'),
    (19, '罗婉清', '2026-06-06'),
    (20, '梁博文', '2026-06-20'),
    (21, '宋若曦', '2026-07-11'),
    (22, '唐一鸣', '2026-08-08'),
    (23, '许清妍', '2026-08-23'),
    (24, '韩志远', '2026-09-12');

-- 36 条祈愿（1 ~ 3 月）
INSERT INTO wishes (id, visitor_id, type, content, date) VALUES
    (1,  1,  '绘马',   '希望今年顺利通过研究生考试',     '2026-01-03'),
    (2,  2,  '御神签', '祈求新的一年工作顺心',           '2026-01-05'),
    (3,  3,  '祈愿铃', '愿家人身体健康',                 '2026-01-10'),
    (4,  4,  '绘马',   '希望小店生意兴隆',               '2026-01-18'),
    (5,  5,  '其他',   '祈求与多年未见的老友重逢',       '2026-01-24'),
    (6,  1,  '御神签', '祈求期末考试顺利通过',           '2026-01-31'),
    (7,  6,  '绘马',   '愿父母手术顺利、早日康复',       '2026-02-01'),
    (8,  7,  '御神签', '祈求实习能拿到留用机会',         '2026-02-07'),
    (9,  8,  '祈愿铃', '愿球队今年能打进联赛决赛',       '2026-02-14'),
    (10, 9,  '绘马',   '希望搬家顺利、新居平安',         '2026-02-21'),
    (11, 2,  '绘马',   '愿与恋人的感情长久',             '2026-02-28'),
    (12, 10, '御神签', '问今年考研复试能否通过',         '2026-03-02'),
    (13, 1,  '祈愿铃', '愿复试顺利、导师愿意收下我',     '2026-03-08'),
    (14, 11, '绘马',   '希望春招能拿到满意的录用通知',   '2026-03-15'),
    (15, 12, '其他',   '祈求奶奶的腿疾好转',             '2026-03-22'),
    -- 4 ~ 10 月
    (16, 14, '绘马',   '愿新店开业大吉、客流不断',       '2026-04-04'),
    (17, 13, '御神签', '问与家人的误会能否解开',         '2026-04-12'),
    (18, 3,  '绘马',   '希望妹妹的高考复习顺利',         '2026-04-19'),
    (19, 15, '祈愿铃', '愿自己坚持晨跑、早睡早起',       '2026-04-26'),
    (20, 16, '御神签', '祈求毕业论文答辩顺利',           '2026-05-03'),
    (21, 1,  '御神签', '问研究生录取结果如何',           '2026-05-16'),
    (22, 17, '绘马',   '希望宝宝健康成长',               '2026-05-20'),
    (23, 6,  '御神签', '问父母术后复查结果',             '2026-05-30'),
    (24, 19, '绘马',   '愿花店生意稳定',                 '2026-06-06'),
    (25, 2,  '其他',   '祈求今年能学会弹钢琴',           '2026-06-20'),
    (26, 20, '御神签', '问异地恋能否修成正果',           '2026-06-27'),
    (27, 21, '绘马',   '希望暑期支教一切顺利',           '2026-07-11'),
    (28, 10, '绘马',   '愿与室友相处融洽',               '2026-07-18'),
    (29, 1,  '绘马',   '祈求研究生生活顺利',             '2026-07-26'),
    (30, 22, '御神签', '祈求新工作顺利入职',             '2026-08-08'),
    (31, 3,  '御神签', '问妹妹的高考录取结果',           '2026-08-15'),
    (32, 23, '祈愿铃', '愿外婆身体健康',                 '2026-08-23'),
    (33, 24, '绘马',   '希望新店装修顺利',               '2026-09-12'),
    (34, 14, '御神签', '问店里下半年的生意走势',         '2026-09-20'),
    (35, 18, '绘马',   '祈求家人平安',                   '2026-10-03'),
    (36, 2,  '御神签', '问今年能否顺利升职',             '2026-10-11');

-- 15 块绘马：每条「绘马」类祈愿对应一块；9 月、10 月的两块尚未挂出
INSERT INTO ema (id, wish_id, is_hung, hung_date) VALUES
    (1,  1,  1, '2026-01-03'),
    (2,  4,  1, '2026-01-19'),
    (3,  7,  1, '2026-02-01'),
    (4,  10, 1, '2026-02-21'),
    (5,  11, 1, '2026-02-28'),
    (6,  14, 1, '2026-03-15'),
    (7,  16, 1, '2026-04-04'),
    (8,  18, 1, '2026-04-20'),
    (9,  22, 1, '2026-05-20'),
    (10, 24, 1, '2026-06-06'),
    (11, 27, 1, '2026-07-11'),
    (12, 28, 1, '2026-07-18'),
    (13, 29, 1, '2026-07-26'),
    (14, 33, 0, NULL),
    (15, 35, 0, NULL);

-- 13 支御神签：每条「御神签」类祈愿对应一支；后 3 支尚未领取
INSERT INTO omikuji (id, wish_id, rank, is_claimed, claimed_date) VALUES
    (1,  2,  '大吉', 1, '2026-01-05'),
    (2,  6,  '吉',   1, '2026-01-31'),
    (3,  8,  '中吉', 1, '2026-02-08'),
    (4,  12, '小吉', 1, '2026-03-02'),
    (5,  17, '凶',   1, '2026-04-12'),
    (6,  20, '吉',   1, '2026-05-03'),
    (7,  21, '大吉', 1, '2026-05-17'),
    (8,  23, '中吉', 1, '2026-05-30'),
    (9,  26, '小吉', 0, NULL),
    (10, 30, '吉',   1, '2026-08-08'),
    (11, 31, '大吉', 1, '2026-08-16'),
    (12, 34, '凶',   0, NULL),
    (13, 36, '中吉', 0, NULL);

-- 4 个活动：负责人都是已经来过的参拜者
INSERT INTO events (id, name, event_date, organizer_id) VALUES
    (1, '新年参拜祈愿会',   '2026-01-03', 1),
    (2, '春季绘马奉纳祭',   '2026-04-04', 2),
    (3, '夏日祈愿铃祭',     '2026-07-11', 10),
    (4, '秋季收获感谢祭',   '2026-10-11', 3);

COMMIT;

-- ============================================================
-- 9. 报表查询
-- ============================================================

-- Q1
-- 每个月的祈愿数量（按 'YYYY-MM' 分组），数量多的月份在前。
SELECT strftime('%Y-%m', date) AS month,
       COUNT(*)                 AS wish_count
FROM wishes
GROUP BY strftime('%Y-%m', date)
ORDER BY wish_count DESC, month ASC;

-- Q2
-- 祈愿数量最多的前 3 名参拜者。
SELECT v.name      AS name,
       COUNT(w.id) AS wish_count
FROM visitors v
JOIN wishes w ON w.visitor_id = v.id
GROUP BY v.id, v.name
ORDER BY wish_count DESC, v.name ASC
LIMIT 3;

-- Q3
-- 尚未领取的御神签：签文等级 + 对应参拜者姓名。
SELECT o.rank AS rank,
       v.name AS name
FROM omikuji o
JOIN wishes w   ON w.id = o.wish_id
JOIN visitors v ON v.id = w.visitor_id
WHERE o.is_claimed = 0
ORDER BY o.id;
