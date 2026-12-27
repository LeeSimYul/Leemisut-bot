-- sql/reader_role.sql
-- 집 PC 의 백업 · 감시 스크립트(ops/)가 쓰는 '읽기 전용' DB 계정을 만듭니다.
--
-- 언제 쓰나요?
--   한 번만 실행하면 됩니다. 다시 실행해도 안전합니다 (있으면 건너뛰거나 같은 값으로 덮어씁니다).
--
-- 무엇을 하나요?
--   1. 봇의 하트비트 표 bot_health 와 삭제 요청 표 deletion_requests 를 만들고 RLS 를 켭니다.
--      (봇도 켜질 때 같은 표를 만들지만 RLS 는 켜지 않습니다)
--   2. leemisut_reader 계정을 만듭니다. 처음엔 로그인할 수 없는 상태(NOLOGIN)입니다.
--   3. 모든 표를 '읽기만' 할 수 있게 권한과 RLS 읽기 규칙을 줍니다. 쓰기 규칙은 만들지 않습니다.
--
-- 비밀번호는 이 파일에 없습니다.
--   Supabase 대시보드 → SQL Editor 에서 직접 아래 한 줄을 실행하세요. (스니펫으로 저장하지 마세요)
--     ALTER ROLE leemisut_reader WITH LOGIN PASSWORD '직접 정한 긴 비밀번호';

-- 1. 하트비트 표 · 삭제 요청 표 (database.py 의 POSTGRES_SCHEMA 와 같은 정의)
CREATE TABLE IF NOT EXISTS public.bot_health (
    id          SMALLINT    PRIMARY KEY CHECK (id = 1),
    last_beat   TIMESTAMPTZ NOT NULL,
    started_at  TIMESTAMPTZ NOT NULL,
    version     TEXT        NOT NULL,
    db_kind     TEXT        NOT NULL,
    admin_count INTEGER     NOT NULL,
    guild_count INTEGER     NOT NULL,
    discord_py  TEXT        NOT NULL
);

ALTER TABLE public.bot_health ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.deletion_requests (
    user_id    BIGINT PRIMARY KEY,
    deleted_at TEXT   NOT NULL
);

ALTER TABLE public.deletion_requests ENABLE ROW LEVEL SECURITY;

-- 2. 읽기 전용 계정
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leemisut_reader') THEN
        CREATE ROLE leemisut_reader NOLOGIN;
    END IF;
END
$$;

ALTER ROLE leemisut_reader CONNECTION LIMIT 3;
ALTER ROLE leemisut_reader SET default_transaction_read_only = on;
ALTER ROLE leemisut_reader SET statement_timeout = '60s';

-- 3. 권한: 읽기만
GRANT USAGE ON SCHEMA public TO leemisut_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO leemisut_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT SELECT ON TABLES TO leemisut_reader;

-- 4. RLS 읽기 규칙 (표 9개). RLS 가 켜진 표는 규칙이 없으면 아무 행도 보이지 않습니다.
DROP POLICY IF EXISTS leemisut_reader_select ON public.users;
CREATE POLICY leemisut_reader_select ON public.users FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.sign_words;
CREATE POLICY leemisut_reader_select ON public.sign_words FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.quiz_logs;
CREATE POLICY leemisut_reader_select ON public.quiz_logs FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.user_bookmarks;
CREATE POLICY leemisut_reader_select ON public.user_bookmarks FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.user_quiz_notes;
CREATE POLICY leemisut_reader_select ON public.user_quiz_notes FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.sign_sentences;
CREATE POLICY leemisut_reader_select ON public.sign_sentences FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.sentence_submissions;
CREATE POLICY leemisut_reader_select ON public.sentence_submissions FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.bot_health;
CREATE POLICY leemisut_reader_select ON public.bot_health FOR SELECT TO leemisut_reader USING (true);

DROP POLICY IF EXISTS leemisut_reader_select ON public.deletion_requests;
CREATE POLICY leemisut_reader_select ON public.deletion_requests FOR SELECT TO leemisut_reader USING (true);
