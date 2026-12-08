-- ============================================================================
-- 博丽神社参拜与祈愿管理系统 —— SQLite 数据库脚本
-- 用法: sqlite3 shrine.db < shrine_db.sql
-- 说明: 日期统一使用 'YYYY-MM-DD' 文本, 并用 GLOB + strftime 往返比较保证是真实日历日期;
--       所有外键均显式声明, 并由 PRAGMA foreign_keys = ON 强制。
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- 1. 参拜者
--    不存储“是否为常客”等可由祈愿数量推导的派生值。
-- ---------------------------------------------------------------------------
CREATE TABLE visitors (
    id               INTEGER PRIMARY KEY,
    name             TEXT    NOT NULL,
    first_visit_date TEXT    NOT NULL
        CHECK (first_visit_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
               AND strftime('%Y-%m-%d', first_visit_date) IS NOT NULL
               AND strftime('%Y-%m-%d', first_visit_date) = first_visit_date)
);

-- ---------------------------------------------------------------------------
-- 2. 祈愿
-- ---------------------------------------------------------------------------
CREATE TABLE wishes (
    id         INTEGER PRIMARY KEY,
    visitor_id INTEGER NOT NULL,
    type       TEXT    NOT NULL
        CHECK (type IN ('绘马', '御神签', '祈愿铃', '其他')),
    content    TEXT    NOT NULL,
    date       TEXT    NOT NULL
        CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
               AND strftime('%Y-%m-%d', date) IS NOT NULL
               AND strftime('%Y-%m-%d', date) = date),
    FOREIGN KEY (visitor_id) REFERENCES visitors(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

-- ---------------------------------------------------------------------------
-- 3. 绘马（与祈愿一对一）
-- ---------------------------------------------------------------------------
CREATE TABLE ema (
    id        INTEGER PRIMARY KEY,
    wish_id   INTEGER NOT NULL,
    is_hung   INTEGER NOT NULL DEFAULT 0 CHECK (is_hung IN (0, 1)),
    hung_date TEXT
        CHECK (hung_date IS NULL
               OR (hung_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                   AND strftime('%Y-%m-%d', hung_date) IS NOT NULL
                   AND strftime('%Y-%m-%d', hung_date) = hung_date)),
    CHECK ((is_hung = 0 AND hung_date IS NULL)
        OR (is_hung = 1 AND hung_date IS NOT NULL)),
    FOREIGN KEY (wish_id) REFERENCES wishes(id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------------------------------------------------------------------------
-- 4. 御神签（与祈愿一对一）
-- ---------------------------------------------------------------------------
CREATE TABLE omikuji (
    id           INTEGER PRIMARY KEY,
    wish_id      INTEGER NOT NULL,
    rank         TEXT    NOT NULL
        CHECK (rank IN ('大吉', '吉', '中吉', '小吉', '凶')),
    is_claimed   INTEGER NOT NULL DEFAULT 0 CHECK (is_claimed IN (0, 1)),
    claimed_date TEXT
        CHECK (claimed_date IS NULL
               OR (claimed_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                   AND strftime('%Y-%m-%d', claimed_date) IS NOT NULL
                   AND strftime('%Y-%m-%d', claimed_date) = claimed_date)),
    CHECK ((is_claimed = 0 AND claimed_date IS NULL)
        OR (is_claimed = 1 AND claimed_date IS NOT NULL)),
    FOREIGN KEY (wish_id) REFERENCES wishes(id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------------------------------------------------------------------------
-- 5. 神社活动
-- ---------------------------------------------------------------------------
CREATE TABLE events (
    id         INTEGER PRIMARY KEY,
    name       TEXT    NOT NULL,
    event_date TEXT    NOT NULL
        CHECK (event_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
               AND strftime('%Y-%m-%d', event_date) IS NOT NULL
               AND strftime('%Y-%m-%d', event_date) = event_date),
    leader_id  INTEGER NOT NULL,
    FOREIGN KEY (leader_id) REFERENCES visitors(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

-- ---------------------------------------------------------------------------
-- 索引: 覆盖全部外键列 + wishes(date)
-- ema/omikuji 与 wishes 为一对一, 因此用 UNIQUE 索引同时保证唯一性与外键索引。
-- ---------------------------------------------------------------------------
CREATE INDEX        idx_wishes_visitor_id  ON wishes(visitor_id);
CREATE INDEX        idx_wishes_date        ON wishes(date);
CREATE UNIQUE INDEX idx_ema_wish_id        ON ema(wish_id);
CREATE UNIQUE INDEX idx_omikuji_wish_id    ON omikuji(wish_id);
CREATE INDEX        idx_events_leader_id   ON events(leader_id);

-- ============================================================================
-- 种子数据（2026-01 ~ 2026-10）
-- ============================================================================
BEGIN;

-- 参拜者: 23 人
INSERT INTO visitors (id, name, first_visit_date) VALUES
    (1,  '林晓雯', '2026-01-03'),
    (2,  '陈志远', '2026-01-05'),
    (3,  '王雅琴', '2026-01-10'),
    (4,  '张明辉', '2026-01-18'),
    (5,  '刘思涵', '2026-02-02'),
    (6,  '赵子豪', '2026-02-14'),
    (7,  '黄丽华', '2026-02-20'),
    (8,  '周建国', '2026-03-01'),
    (9,  '吴佳怡', '2026-03-08'),
    (10, '徐浩然', '2026-03-15'),
    (11, '孙敏',   '2026-04-04'),
    (12, '马振宇', '2026-04-12'),
    (13, '朱婷婷', '2026-04-25'),
    (14, '胡海涛', '2026-05-02'),
    (15, '郭雪梅', '2026-05-16'),
    (16, '何俊杰', '2026-06-06'),
    (17, '高若琳', '2026-06-20'),
    (18, '罗伟东', '2026-07-07'),
    (19, '梁静怡', '2026-07-19'),
    (20, '宋文博', '2026-08-08'),
    (21, '郑秋月', '2026-09-05'),
    (22, '谢雨桐', '2026-09-26'),
    (23, '冯子轩', '2026-10-03');

-- 祈愿: 32 条（绘马 12 / 御神签 13 / 祈愿铃 4 / 其他 3）
INSERT INTO wishes (id, visitor_id, type, content, date) VALUES
    (1,  1,  '绘马',   '祈求家人身体健康',     '2026-01-03'),
    (2,  2,  '御神签', '问事业前程',           '2026-01-05'),
    (3,  3,  '祈愿铃', '愿考试顺利通过',       '2026-01-10'),
    (4,  4,  '绘马',   '希望小店生意兴隆',     '2026-01-18'),
    (5,  1,  '其他',   '感谢神社一年的庇佑',   '2026-01-25'),
    (6,  5,  '御神签', '问感情运势',           '2026-02-02'),
    (7,  6,  '绘马',   '愿与恋人百年好合',     '2026-02-14'),
    (8,  7,  '祈愿铃', '求家人手术平安',       '2026-02-20'),
    (9,  2,  '绘马',   '愿孩子学业进步',       '2026-02-27'),
    (10, 8,  '御神签', '问转职是否顺利',       '2026-03-01'),
    (11, 9,  '绘马',   '希望考研成功上岸',     '2026-03-08'),
    (12, 10, '其他',   '为远行求平安符',       '2026-03-15'),
    (13, 3,  '御神签', '问搬家吉凶',           '2026-03-22'),
    (14, 11, '绘马',   '愿父母安度晚年',       '2026-04-04'),
    (15, 12, '御神签', '问投资是否可行',       '2026-04-12'),
    (16, 13, '祈愿铃', '求病情早日康复',       '2026-04-25'),
    (17, 1,  '御神签', '问公司扩张时机',       '2026-04-30'),
    (18, 14, '绘马',   '愿工程顺利竣工',       '2026-05-02'),
    (19, 15, '御神签', '问婚姻缘分',           '2026-05-16'),
    (20, 1,  '绘马',   '祈求工作稳定',         '2026-05-24'),
    (21, 16, '祈愿铃', '愿高考金榜题名',       '2026-06-06'),
    (22, 17, '御神签', '问留学申请结果',       '2026-06-20'),
    (23, 2,  '御神签', '问合作项目前景',       '2026-06-28'),
    (24, 18, '绘马',   '希望家人和睦',         '2026-07-07'),
    (25, 19, '御神签', '问求职能否成功',       '2026-07-19'),
    (26, 1,  '绘马',   '愿外婆早日康复',       '2026-07-26'),
    (27, 20, '绘马',   '祈求比赛取得好成绩',   '2026-08-08'),
    (28, 21, '御神签', '问搬迁新居吉日',       '2026-09-05'),
    (29, 22, '其他',   '还愿并献上谢礼',       '2026-09-26'),
    (30, 3,  '御神签', '问感情能否复合',       '2026-09-28'),
    (31, 23, '绘马',   '愿新店开业大吉',       '2026-10-03'),
    (32, 2,  '御神签', '问明年事业走势',       '2026-10-11');

-- 绘马: 10 块（均对应 type='绘马' 的祈愿; 未挂出者 hung_date 为 NULL）
INSERT INTO ema (id, wish_id, is_hung, hung_date) VALUES
    (1,  1,  1, '2026-01-04'),
    (2,  4,  1, '2026-01-19'),
    (3,  7,  1, '2026-02-15'),
    (4,  9,  0, NULL),
    (5,  11, 1, '2026-03-09'),
    (6,  14, 1, '2026-04-05'),
    (7,  18, 1, '2026-05-03'),
    (8,  20, 1, '2026-05-25'),
    (9,  24, 1, '2026-07-08'),
    (10, 27, 0, NULL);

-- 御神签: 10 支（均对应 type='御神签' 的祈愿; 未领取者 claimed_date 为 NULL）
INSERT INTO omikuji (id, wish_id, rank, is_claimed, claimed_date) VALUES
    (1,  2,  '吉',   1, '2026-01-05'),
    (2,  6,  '中吉', 1, '2026-02-02'),
    (3,  10, '大吉', 0, NULL),
    (4,  13, '小吉', 1, '2026-03-22'),
    (5,  15, '凶',   0, NULL),
    (6,  17, '吉',   1, '2026-05-01'),
    (7,  19, '中吉', 0, NULL),
    (8,  22, '大吉', 1, '2026-06-21'),
    (9,  25, '小吉', 0, NULL),
    (10, 28, '吉',   1, '2026-09-06');

-- 神社活动: 4 个
INSERT INTO events (id, name, event_date, leader_id) VALUES
    (1, '初诣祈福祭', '2026-02-11', 1),
    (2, '春季例大祭', '2026-04-18', 8),
    (3, '夏日纳凉祭', '2026-07-25', 2),
    (4, '秋季收获祭', '2026-10-17', 14);

COMMIT;

-- ============================================================================
-- 查询
-- ============================================================================

-- Q1 统计每个月的祈愿数量（按 'YYYY-MM' 分组），按数量降序排列
SELECT strftime('%Y-%m', w.date) AS month,
       COUNT(*)                  AS wish_count
FROM wishes AS w
GROUP BY month
ORDER BY wish_count DESC;

-- Q2 祈愿数量最多的前 3 名参拜者，输出姓名与祈愿数量，按祈愿数量降序
SELECT v.name        AS visitor_name,
       COUNT(w.id)   AS wish_count
FROM visitors AS v
JOIN wishes   AS w ON w.visitor_id = v.id
GROUP BY v.id, v.name
ORDER BY wish_count DESC
LIMIT 3;

-- Q3 所有尚未领取的御神签，输出签文等级与对应参拜者姓名
SELECT o.rank AS rank,
       v.name AS visitor_name
FROM omikuji  AS o
JOIN wishes   AS w ON w.id = o.wish_id
JOIN visitors AS v ON v.id = w.visitor_id
WHERE o.is_claimed = 0
ORDER BY o.id;
