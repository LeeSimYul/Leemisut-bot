-- ============================================================================
-- Supabase 공개 API(anon · authenticated) 권한 회수  ✅ 2026-12-27 운영 DB 에 적용 (revoke_public_api_privileges)
-- ============================================================================
-- 왜?  봇은 DATABASE_URL(postgres 계정)로만 DB 에 접속하고, Supabase 의 REST/GraphQL API 는
--      쓰지 않습니다. 그런데 public 스키마의 테이블은 기본으로 anon · authenticated 역할에도
--      권한이 열려 있어, 프로젝트의 공개(anon) 키가 새면 API 로 유저 기록을 읽거나 바꿀 수 있습니다.
--      쓰지 않는 문을 닫아 두는 작업입니다. (봇 동작에는 영향이 없습니다)
--
-- 실행 순서 (관리자 승인 후)
--   1) scripts/backup_db.py 로 백업을 먼저 받고 --verify 로 확인합니다.
--   2) Supabase 대시보드 → SQL Editor 에서 아래 [미리 보기] 로 지금 권한을 확인합니다.
--   3) [회수] 블록을 실행합니다. (한 트랜잭션이라 중간에 실패하면 모두 취소)
--   4) [미리 보기] 를 다시 실행해 anon · authenticated 줄이 사라졌는지 확인하고, /상태 로 봇을 확인합니다.
--
-- 되돌리기: 맨 아래 [되돌리기] 블록 (Supabase 기본값으로 다시 엽니다)
-- ============================================================================

-- [미리 보기] anon · authenticated 가 가진 public 스키마 권한
SELECT grantee, table_name, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS privileges
FROM information_schema.role_table_grants
WHERE table_schema = 'public' AND grantee IN ('anon', 'authenticated')
GROUP BY grantee, table_name
ORDER BY table_name, grantee;

-- [회수]
BEGIN;
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;
-- 앞으로 만들 테이블에도 자동으로 열리지 않도록 (postgres 계정이 만드는 객체 기준)
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES    FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated;
COMMIT;

-- [되돌리기] (필요할 때만)
-- BEGIN;
-- GRANT ALL ON ALL TABLES    IN SCHEMA public TO anon, authenticated;
-- GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated;
-- GRANT ALL ON ALL FUNCTIONS IN SCHEMA public TO anon, authenticated;
-- ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES    TO anon, authenticated;
-- ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO anon, authenticated;
-- ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon, authenticated;
-- COMMIT;
