-- 학문탐색 지도 DB 구조
-- Supabase SQL Editor에 통째로 붙여 넣고 Run 한다. 데이터는 load_bundle()로 넣는다 (11절).
-- 주의: 첫 줄이 기존 표를 지운다. 이미 넣은 데이터가 있으면 함께 사라진다.

drop table if exists sec_titles, path_nodes, paths, node_sources, discipline_groups, groups, discipline_frames, edge_frames, frames, discipline_edge_types, discipline_axes, edges, sources, edge_types,
  node_disciplines, disciplines, nodes, node_kinds, places, people, relations, entities cascade;

-- 1. 노드 종류와 단계
--   depth: 상하위 사다리에서 몇 단계인지. 1 단과대학 → 2 전공 → 3 분야 → 4 단원 → 5 세부 분야 → 6 개념
--   단계는 노드마다 적지 않고 종류에 붙인다. 상위 링크는 숫자가 작은 단계로만 걸 수 있다(단계를 건너뛰는 것은 된다)
--   인물·공간·사건·저작은 사다리 밖의 메타데이터라 단계가 없다
create table node_kinds (
  name text primary key,
  depth smallint check (depth between 1 and 9),
  depth_name text
);
insert into node_kinds (name, depth, depth_name) values
  ('단과대학', 1, '단과대학'),
  ('전공', 2, '전공'), ('학문', 2, '전공'),                 -- 학문(수학)은 전공(수리과학부)이 다루는 학문으로, 같은 단계다
  ('하위분야', 3, '분야'), ('강의', 3, '분야'),             -- 해석학 같은 분야, 또는 그 분야를 가르치는 교과목
  ('단원', 4, '단원'),                                      -- 분야를 기준 하나로 나눈 덩어리 (예: 선형대수 → 벡터공간, 선형변환과 행렬)
  ('그룹', 5, '세부 분야'),                                 -- 고윳값·대각화 같은 개념 묶음
  ('개념', 6, '개념'), ('방법', 6, '개념'), ('문제', 6, '개념'),
  ('인물', null, '메타데이터'), ('공간', null, '메타데이터'), ('사건', null, '메타데이터'), ('저작', null, '메타데이터'),
  ('시대', null, '메타데이터');                             -- 시대·사조. year~year_end 구간을 가진다

-- 2. 노드: 개념, 인물, 장소, 학문까지 모든 것이 노드다
create table nodes (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  kind text not null references node_kinds(name) on update cascade,
  year int,                        -- 시간 (기원전은 음수)
  year_end int,
  hashtags text[] default '{}',
  aliases text[] default '{}',     -- 동의어·영문·한자. 검색에 쓴다
  tier text not null default '핵심' check (tier in ('핵심','확장','선택')),   -- 입문 경로에 꼭 필요한지
  level text check (level in ('고등학교','학부','대학원','연구')),          -- 연구는 플러그인 층으로 기본 화면에서 숨긴다
  inner_view text,                 -- 이 노드 안으로 들어가면 쓸 뷰 (선후관계, 시간순, 인물, 상하위, 네트워크)
  pos_x int, pos_y int,            -- 직접 배치한 자리. 비우면 자동 배치
  color text,                      -- 학문 노드의 색
  lat double precision,            -- 공간 노드의 위도 (지도 보기)
  lng double precision,            -- 공간 노드의 경도
  kdc text,
  division_basis text,             -- 구분 기준: 이 노드의 자식들을 무엇으로 나눴는지 (랑가나단: 한 배열에는 기준 하나)                        -- 분류번호(KDC). 학문·하위분야·강의에 단다. 서가 자리처럼 하나만
  course_code text,                -- 강의: 교과목번호 (예: 4190.407)
  credits smallint,                -- 강의: 학점
  year_level smallint check (year_level between 1 and 6),   -- 강의: 권장 학년
  semester smallint check (semester in (1, 2)),               -- 강의: 권장 학기
  requirement text,                -- 강의: 이수 구분. 전공필수·전공선택 외에 요람 표기(필수 표시(*), 선택 필수(*) 등)를 그대로 둔다
  url text,                        -- 전공·강의: 원본 교과과정 페이지
  status text not null default '후보' check (status in ('후보','검토','확정')),
  created_at timestamptz default now(),
  unique (name, kind)
);

-- 7. 출처: 교재, 논문, 강의노트. 노드와 간선이 어느 출처에서 왔는지 적는다 (간선이 가리키므로 먼저 만든다)
create table sources (
  id text primary key,
  title text not null,
  kind text,                       -- 교재, 논문, 강의노트·자료, 세미나 자료
  url text,
  detail text                      -- 이 출처로 무엇을 주장하고 무엇은 주장하지 않는지
);
-- 3~5. 간선: 가족 · 종류 · 역할 틀 · 근거 네 층 (설계 문서 「학문탐색 지도 간선 체계 설계」)
--   1층 가족과 2층 종류는 edge_types에 한 번만 적는다. 경로 계산과 순환 검사는 이 표만 본다
--   3층 역할 틀은 frames에 정의하고 edge_frames로 간선마다 여러 개 붙인다. 보기 필터와 읽는 방식만 정한다
--   4층 근거(라벨, 출처, 작성자, 상태, 날짜)는 edges에 간선마다 적는다
--   방향 규칙: 연관 종류는 기대는 쪽이 출발, 기대어지는 쪽이 도착이다 (선행: 뒤에 배울 것 → 먼저 배울 것)

-- 3. 2층 종류
create table edge_types (
  name text primary key,
  family text not null check (family in ('동의','계층','연관')),       -- 1층 가족. 고정 3개
  grp text check (grp in ('순서','논증','쓰임','개념적','사건')),       -- 연관 가족 안의 묶음
  direction text,                  -- 출발 → 도착을 어떻게 읽는지 (예: 결과 → 원인)
  transitive text not null check (transitive in ('O','X','△')),        -- O: 이어서 추론, △: 연쇄로 그리기만, X: 한 칸
  is_symmetric boolean not null default false,                            -- 대칭이면 한 쌍에 한 번만 저장한다
  source_kinds text[],             -- 출발에 올 수 있는 노드 종류 (비우면 아무거나)
  target_kinds text[],             -- 도착에 올 수 있는 노드 종류
  meta boolean not null default false,   -- 인물·장소처럼 기본 화면에서 숨기는 보조 연결
  description text,                -- 읽는 법에 보이는 설명
  basis text,                      -- 빌려 온 표준·이론
  ord smallint,
  check ((family = '연관') = (grp is not null))
);

-- 4. 간선: 출발(source)에서 도착(target)으로 거는 링크 하나와 4층 근거
create table edges (
  id uuid primary key default gen_random_uuid(),
  source_id uuid not null references nodes(id) on delete cascade,
  target_id uuid not null references nodes(id) on delete cascade,
  type text not null references edge_types(name) on update cascade,
  label text,                      -- 관계를 한 줄 명제로 쓴 문장
  evidence text references sources(id) on update cascade on delete set null,   -- 출처
  author text not null default '자동 생성' check (author in ('세미나원','자동 생성')),
  status text not null default '후보' check (status in ('후보','검토','확정')),
  updated_on date not null default current_date,
  grade text not null default '권장' check (grade in ('권장','확장','분야 간')),  -- 권장: 기본 경로, 확장: 선택 심화, 분야 간: 교재·분과를 넘는 연결
  secondary boolean not null default false,   -- 구성원 간선 중 다중 소속의 보조 소속 (주 소속은 하나)
  frameless boolean not null default false,   -- 역할 틀을 판정했고 맞는 틀이 없음 (틀이 없고 이것도 false면 아직 판정하지 않은 간선)
  created_at timestamptz default now(),
  unique (source_id, target_id, type),
  check (source_id <> target_id)
);
create index on edges (source_id);
create index on edges (target_id);
create index on edges (type);
create index on nodes using gin (hashtags);

-- 5. 3층 역할 틀: 간선을 어떤 장면으로 읽을지와 양 끝의 역할 이름
--   틀은 역할 두 개를 갖고, 간선에 붙일 때 출발 쪽 역할(source_role)을 적는다. 도착 쪽은 나머지 역할이다
--   같은 틀이라도 종류에 따라 출발 역할이 바뀐다 (가설–검증: 지지면 가설이 출발, 반박이면 검증이 출발)
create table frames (
  name text primary key,           -- 예: 문제–해결
  role_a text not null,
  role_b text not null,
  default_source_role text not null,
  fit_types text[] not null default '{}',   -- 어울리는 2층 종류. 맞지 않는 종류에 붙으면 경고만 한다
  basis text,
  ord smallint,
  check (role_a <> role_b and default_source_role in (role_a, role_b))
);
create table edge_frames (
  edge_id uuid not null references edges(id) on delete cascade,
  frame text not null references frames(name) on update cascade on delete cascade,
  source_role text not null,
  primary key (edge_id, frame)     -- 같은 틀은 간선 하나에 한 번만
);
create table discipline_frames (   -- 학문마다 기본으로 켜 둘 틀
  discipline_id uuid not null references nodes(id) on delete cascade,
  frame text not null references frames(name) on update cascade on delete cascade,
  primary key (discipline_id, frame)
);

-- 5-1. 학문 묶음: 홈 화면의 학문 구조도 (세미나 분류 축: 형식 → 경험 기초 → 응용)
--   tier 0 형식 학문, 1 경험 학문의 기초(자연·사회·인문), 2 응용(공학·농생명·의약·경영생활·교육·예술)
create table groups (
  key text primary key,
  name text not null,
  tier smallint not null check (tier between 0 and 2),
  blurb text,                      -- 화면에 보이는 한 줄 설명
  view text,                       -- 이 묶음에 먼저 권하는 보기 (tree, order, time ...)
  ord smallint
);
create table discipline_groups (
  discipline_id uuid primary key references nodes(id) on delete cascade,
  grp text not null references groups(key) on update cascade,
  note text                        -- 걸치는 학문이면 왜 이 묶음에 두었는지
);

-- 6. 2축 분류: 학문이 각 칸에 얼마나 속하는지
create table discipline_axes (
  discipline_id uuid not null references nodes(id) on delete cascade,
  epistemic text not null check (epistemic in ('논리·수학적','통계·경험적','해석적')),
  purpose text not null check (purpose in ('설명','예측','처방','표현')),
  weight numeric not null check (weight > 0 and weight <= 1),
  primary key (discipline_id, epistemic, purpose)
);

create table node_sources (
  node_id uuid not null references nodes(id) on delete cascade,
  source_id text not null references sources(id) on update cascade on delete cascade,
  section text not null default '', -- 교재 절 (예: 1.2, A:3.1). 선후관계 보기와 커리큘럼의 기본 순서가 된다. 한 개념이 여러 절에 나오면 행도 여럿
  origin text,                     -- 목차에서 추출, 추가 키워드, 대화에서 보충 등
  primary key (node_id, source_id, section)
);

-- 8. 탐색 경로: 이름 붙은 노드 순서 (예: 기저에서 푸리에 해석으로)
create table paths (id text primary key, name text not null, note text);
create table path_nodes (
  path_id text not null references paths(id) on update cascade on delete cascade,
  node_id uuid not null references nodes(id) on delete cascade,
  ord int not null,
  primary key (path_id, ord)
);

-- 9. 권한: 누구나 읽기, 로그인한 세미나원만 쓰기
do $$
declare t text;
begin
  foreach t in array array['node_kinds','nodes','edge_types','edges','frames','edge_frames','discipline_frames','groups','discipline_groups','discipline_axes','sources','node_sources','paths','path_nodes'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy "읽기" on %I for select using (true)', t);
    execute format('create policy "쓰기" on %I for all to authenticated using (true) with check (true)', t);
  end loop;
end $$;

-- 10. 자동 검사 (설계 문서 8절). 1~5번은 어기면 저장을 막고, 6~9번은 edge_warnings 보기로 모은다
create or replace function check_edge() returns trigger language plpgsql as $$
declare t edge_types; ks text; kt text; ds smallint; dt smallint; hit boolean;
begin
  select * into t from edge_types where name = new.type;
  select n.kind, k.depth into ks, ds from nodes n join node_kinds k on k.name = n.kind where n.id = new.source_id;
  select n.kind, k.depth into kt, dt from nodes n join node_kinds k on k.name = n.kind where n.id = new.target_id;
  -- 5. 양 끝 노드 종류
  if t.source_kinds is not null and not ks = any (t.source_kinds) then raise exception '% 간선은 % 노드에서 출발할 수 없다', new.type, ks; end if;
  if t.target_kinds is not null and not kt = any (t.target_kinds) then raise exception '% 간선은 % 노드에 도착할 수 없다', new.type, kt; end if;
  -- 4. 구성원은 아래 단계에서 위 단계로만
  if new.type = '구성원' and ds is not null and dt is not null and ds <= dt then
    raise exception '구성원은 더 위 단계로 걸어야 한다: %단계 → %단계', ds, dt;
  end if;
  -- 대칭 종류는 출발 id가 작은 쪽으로 정규화해 한 번만 저장한다 (6번)
  if t.is_symmetric and exists (select 1 from edges e where e.type = new.type and e.id <> new.id
       and e.source_id = new.target_id and e.target_id = new.source_id) then
    raise exception '% 간선은 대칭이라 이미 반대 방향으로 저장되어 있다', new.type;
  end if;
  -- 2. 비대칭 종류에서 A→B와 B→A를 함께 두지 않는다
  if not t.is_symmetric and exists (select 1 from edges e where e.type = new.type and e.id <> new.id
       and e.source_id = new.target_id and e.target_id = new.source_id) then
    raise exception '% 간선이 반대 방향으로 이미 있다', new.type;
  end if;
  -- 1. 이행이면서 비대칭인 종류에는 순환이 없다: 도착에서 같은 종류를 따라가 출발에 닿으면 막는다
  if t.transitive = 'O' and not t.is_symmetric then
    with recursive walk (id) as (
      select new.target_id
      union select e.target_id from edges e join walk w on e.source_id = w.id where e.type = new.type and e.id <> new.id
    ) select exists (select 1 from walk where id = new.source_id) into hit;
    if hit then raise exception '% 간선에 순환이 생긴다', new.type; end if;
  end if;
  -- 3. 같은 쌍에 계층과 연관을 함께 걸지 않는다 (계층을 이어 따라간 위쪽까지, 다룬다 제외). 아래쪽까지 포함한 전체 검사는 build.py가 한다
  if new.type <> '다룬다' and t.family = '계층' then
    with recursive up (id) as (
      select new.target_id
      union select e.target_id from edges e join up u on e.source_id = u.id join edge_types x on x.name = e.type where x.family = '계층' and e.id <> new.id
    ) select exists (select 1 from edges e join edge_types x on x.name = e.type where x.family <> '계층' and e.type <> '다룬다'
        and ((e.source_id = new.source_id and e.target_id in (select id from up)) or (e.target_id = new.source_id and e.source_id in (select id from up)))) into hit;
  elsif new.type <> '다룬다' then
    with recursive us (id) as (
      select new.source_id
      union select e.target_id from edges e join us u on e.source_id = u.id join edge_types x on x.name = e.type where x.family = '계층'
    ), ut (id) as (
      select new.target_id
      union select e.target_id from edges e join ut u on e.source_id = u.id join edge_types x on x.name = e.type where x.family = '계층'
    ) select exists (select 1 from us where id = new.target_id) or exists (select 1 from ut where id = new.source_id) into hit;
  end if;
  if hit then raise exception '같은 쌍에 계층 간선과 다른 가족 간선을 함께 걸 수 없다 (%)', new.type; end if;
  new.updated_on := current_date;
  return new;
end $$;
create trigger edges_check before insert or update on edges
  for each row execute function check_edge();

-- 틀을 붙일 때 출발 역할이 그 틀의 역할인지 확인한다 (8번의 앞부분은 막고, 종류가 어울리는지는 경고만)
create or replace function check_edge_frame() returns trigger language plpgsql as $$
declare f frames;
begin
  select * into f from frames where name = new.frame;
  if new.source_role not in (f.role_a, f.role_b) then raise exception '% 틀에 없는 역할이다: %', new.frame, new.source_role; end if;
  return new;
end $$;
create trigger edge_frames_check before insert or update on edge_frames
  for each row execute function check_edge_frame();

-- 경고 6~9번: 저장은 되지만 세미나원이 검토할 목록
create or replace view edge_warnings as
  with recursive same (a, b) as (   -- 같은 개념은 대칭이라 양방향으로 펼친다
    select source_id, target_id from edges where type = '같은 개념'
    union select target_id, source_id from edges where type = '같은 개념')
  select distinct 7 as rule, '같은 개념 묶음이 닫히지 않음' as problem, least(x.a, y.b) as source_id, greatest(x.a, y.b) as target_id
    from same x join same y on x.b = y.a and x.a <> y.b
    where not exists (select 1 from same z where z.a = x.a and z.b = y.b)
  union all
  select 8, '틀이 어울리지 않는 종류에 붙음', e.source_id, e.target_id
    from edge_frames ef join edges e on e.id = ef.edge_id join frames f on f.name = ef.frame where not e.type = any (f.fit_types)
  union all
  select 9, '확정인데 출처가 없음', e.source_id, e.target_id from edges e where e.status = '확정' and e.evidence is null
  union all
  select 10, '역할 틀을 아직 판정하지 않음', e.source_id, e.target_id from edges e
    where e.type not in ('구성원', '다룬다', '인물', '장소') and not e.frameless and not exists (select 1 from edge_frames f where f.edge_id = e.id);

-- 11. 커리큘럼: target을 배우기 위해 먼저 알아야 할 노드 전부
--   순서 묶음에서 이행(O)인 종류(선행, 교재 순서)만 따라간다. with_book이 false면 교재 순서는 빼고 따라간다
create or replace function prerequisites(target uuid, with_book boolean default false)
returns table (id uuid, depth int)
language sql stable as $$
  with recursive pairs as (
    select e.source_id as later_id, e.target_id as first_id
    from edges e join edge_types t on t.name = e.type
    where t.grp = '순서' and t.transitive = 'O' and (with_book or e.type <> '교재 순서')
  ), up (id, depth, path) as (
    select target, 0, array[target]
    union all
    select pr.first_id, u.depth + 1, u.path || pr.first_id
    from pairs pr join up u on pr.later_id = u.id
    where not pr.first_id = any (u.path)
  )
  select id, max(depth) from up group by id;
$$;

-- 12. 필터 함수: root를 향한 링크를 계속 거슬러 모은다
--   descendants(수학의 id)               → 수학 아래 전부
--   descendants(뉴턴의 id, '{인물}')      → 뉴턴이 인물로 걸린 노드
create or replace function descendants(root uuid, via text[] default '{구성원,인물,장소}')
returns table (id uuid, depth int)
language sql stable as $$
  with recursive tree (id, depth, path) as (
    select root, 0, array[root]
    union all
    select e.source_id, t.depth + 1, t.path || e.source_id
    from edges e join tree t on e.target_id = t.id
    where e.type = any (via) and not e.source_id = any (t.path)
  )
  select id, min(depth) from tree group by id;
$$;

-- 현재 위치 경로: leaf에서 주 소속 구성원 링크를 따라 올라간다
create or replace function ancestors(leaf uuid, via text[] default '{구성원}')
returns table (id uuid, depth int)
language sql stable as $$
  with recursive up (id, depth, path) as (
    select leaf, 0, array[leaf]
    union all
    select e.target_id, u.depth + 1, u.path || e.target_id
    from edges e join up u on e.source_id = u.id
    where e.type = any (via) and not e.secondary and not e.target_id = any (u.path)
  )
  select id, min(depth) from up group by id;
$$;

-- 틀 보기: 틀 하나로 간선을 고르고 양 끝 노드의 역할을 함께 돌려준다
create or replace function frame_edges(frame_name text)
returns table (edge_id uuid, source_id uuid, source_role text, target_id uuid, target_role text, type text)
language sql stable as $$
  select e.id, e.source_id, ef.source_role, e.target_id,
         case when ef.source_role = f.role_a then f.role_b else f.role_a end, e.type
  from edge_frames ef join edges e on e.id = ef.edge_id join frames f on f.name = ef.frame
  where ef.frame = frame_name;
$$;
-- 11. 번들 주고받기: 사이트는 export_bundle() 하나로 DB 전체를 읽고, 파일에서 만든 데이터는 load_bundle()로 DB에 넣는다
--   파일(majors, tocs)에서 빌드한 bundle.json을 넣을 때: select load_bundle(content::jsonb) from http_get('<bundle.json 주소>');
--   load_bundle은 같은 id면 고치고 없으면 더하며, 예전에 파일에서 넣었다가 파일에서 빠진 노드·간선은 지운다. n8n이나 세미나원이 DB에 직접 넣은 행은 그대로 남는다
alter table nodes add column if not exists extra jsonb;      -- 표에 칸이 없는 값(세미나원 설명, 관련 절, 핵심어 등)
alter table edges add column if not exists extra jsonb;
alter table frames add column if not exists extra jsonb;
alter table sources add column if not exists short text;     -- 교재 약칭 (예: 캘리스터 재료과학과 공학 (10판))
alter table nodes add column if not exists from_file boolean not null default false;   -- 파일(majors, tocs)에서 넣은 행. 파일에서 사라지면 load_bundle이 지운다
alter table edges add column if not exists from_file boolean not null default false;
create table if not exists sec_titles (                      -- 교재 장·절 제목
  source_id text not null references sources(id) on update cascade on delete cascade,
  sec text not null,
  title text not null,
  primary key (source_id, sec)
);
alter table sec_titles enable row level security;
drop policy if exists "읽기" on sec_titles; create policy "읽기" on sec_titles for select using (true);
drop policy if exists "쓰기" on sec_titles; create policy "쓰기" on sec_titles for all to authenticated using (true) with check (true);

create or replace function _cols(tbl text) returns text[] language sql stable as $$
  select array_agg(column_name::text) from information_schema.columns where table_schema = 'public' and table_name = tbl $$;

-- 번들의 한 표를 넣는다. 표에 있는 칸은 칸으로, 없는 칸은 extra로 간다
create or replace function _upsert(tbl text, pk text[], rows jsonb) returns int language plpgsql as $$
declare cols text[] := _cols(tbl); sets text; n int; has_extra boolean;
begin
  if rows is null or jsonb_array_length(rows) = 0 then return 0; end if;
  has_extra := 'extra' = any (cols);
  if has_extra then
    select jsonb_agg(r || jsonb_build_object('extra', nullif(r - cols, '{}'::jsonb))) into rows from jsonb_array_elements(rows) r;
  end if;
  -- 같은 기본키가 두 번 오면 마지막 것만 남긴다
  execute format('select jsonb_agg(r) from (select distinct on (%s) r from jsonb_array_elements($1) with ordinality as t(r, i) order by %s, i desc) x',
    (select string_agg(format('r->>%L', k), ', ') from unnest(pk) k), (select string_agg(format('r->>%L', k), ', ') from unnest(pk) k)) into rows using rows;
  select string_agg(format('%I = excluded.%I', c, c), ', ') into sets from unnest(cols) c where c <> all (pk) and c <> 'created_at';
  execute format('insert into %I select * from jsonb_populate_recordset(null::%I, $1) on conflict (%s) do %s',
    tbl, tbl, (select string_agg(format('%I', k), ', ') from unnest(pk) k), coalesce('update set ' || sets, 'nothing')) using rows;
  get diagnostics n = row_count; return n;
end $$;

create or replace function load_bundle(b jsonb) returns jsonb language plpgsql security definer set search_path = public as $$
declare out jsonb := '{}'; et jsonb; st jsonb;
begin
  -- build.py가 이미 규칙 검사를 마친 데이터라 한꺼번에 넣는 동안은 간선 검사 트리거를 끈다
  alter table edges disable trigger edges_check;
  alter table edge_frames disable trigger edge_frames_check;
  select jsonb_agg((r - 'symmetric') || jsonb_build_object('is_symmetric', coalesce(r->'is_symmetric', r->'symmetric', 'false'))) into et from jsonb_array_elements(b->'edge_types') r;
  select jsonb_agg(jsonb_build_object('source_id', s.key, 'sec', t.key, 'title', t.value)) into st
    from jsonb_each(coalesce(b->'sec_titles', '{}')) s, jsonb_each_text(s.value) t;
  out := out || jsonb_build_object('node_kinds', _upsert('node_kinds', '{name}', b->'node_kinds'));
  out := out || jsonb_build_object('nodes', _upsert('nodes', '{id}', (select jsonb_agg(r || '{"from_file": true}') from jsonb_array_elements(b->'nodes') r)));
  out := out || jsonb_build_object('edge_types', _upsert('edge_types', '{name}', et));
  out := out || jsonb_build_object('sources', _upsert('sources', '{id}', b->'sources'));
  out := out || jsonb_build_object('sec_titles', _upsert('sec_titles', '{source_id,sec}', st));
  out := out || jsonb_build_object('edges', _upsert('edges', '{id}', (select jsonb_agg(r || '{"from_file": true}') from jsonb_array_elements(b->'edges') r)));
  out := out || jsonb_build_object('frames', _upsert('frames', '{name}', b->'frames'));
  out := out || jsonb_build_object('edge_frames', _upsert('edge_frames', '{edge_id,frame}', b->'edge_frames'));
  out := out || jsonb_build_object('discipline_frames', _upsert('discipline_frames', '{discipline_id,frame}', b->'discipline_frames'));
  out := out || jsonb_build_object('groups', _upsert('groups', '{key}', b->'groups'));
  out := out || jsonb_build_object('discipline_groups', _upsert('discipline_groups', '{discipline_id}', b->'discipline_groups'));
  out := out || jsonb_build_object('discipline_axes', _upsert('discipline_axes', '{discipline_id,epistemic,purpose}', b->'discipline_axes'));
  out := out || jsonb_build_object('node_sources', _upsert('node_sources', '{node_id,source_id,section}', (select jsonb_agg(r || jsonb_build_object('section', coalesce(r->>'section', ''))) from jsonb_array_elements(b->'node_sources') r)));
  out := out || jsonb_build_object('paths', _upsert('paths', '{id}', b->'paths'));
  out := out || jsonb_build_object('path_nodes', _upsert('path_nodes', '{path_id,ord}', b->'path_nodes'));
  -- 파일에서 왔다가 파일에서 빠진 행은 지운다. DB에 직접 넣은 행(from_file = false)은 건드리지 않는다
  with gone as (delete from edges where from_file and id not in (select (r->>'id')::uuid from jsonb_array_elements(b->'edges') r) returning 1)
    select out || jsonb_build_object('edges_removed', count(*)) into out from gone;
  with gone as (delete from nodes where from_file and id not in (select (r->>'id')::uuid from jsonb_array_elements(b->'nodes') r) returning 1)
    select out || jsonb_build_object('nodes_removed', count(*)) into out from gone;
  alter table edges enable trigger edges_check;
  alter table edge_frames enable trigger edge_frames_check;
  return out;
end $$;
revoke execute on function load_bundle(jsonb) from public, anon, authenticated;

-- 사이트가 읽는 한 덩어리. extra는 풀어서 원래 칸처럼 돌려준다
create or replace function export_bundle() returns jsonb language sql stable security definer set search_path = public as $$
  select jsonb_build_object(
    'node_kinds', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from node_kinds x),
    'nodes', (select coalesce(jsonb_agg((to_jsonb(x) - 'extra' - 'created_at' - 'from_file') || coalesce(x.extra, '{}')), '[]') from nodes x),
    'edges', (select coalesce(jsonb_agg((to_jsonb(x) - 'extra' - 'created_at' - 'from_file') || coalesce(x.extra, '{}')), '[]') from edges x),
    'edge_types', (select coalesce(jsonb_agg(to_jsonb(x) order by x.ord), '[]') from edge_types x),
    'frames', (select coalesce(jsonb_agg((to_jsonb(x) - 'extra') || coalesce(x.extra, '{}') order by x.ord), '[]') from frames x),
    'edge_frames', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from edge_frames x),
    'discipline_frames', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from discipline_frames x),
    'groups', (select coalesce(jsonb_agg(to_jsonb(x) order by x.ord), '[]') from groups x),
    'discipline_groups', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from discipline_groups x),
    'discipline_axes', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from discipline_axes x),
    'sources', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from sources x),
    'node_sources', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from node_sources x),
    'paths', (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from paths x),
    'path_nodes', (select coalesce(jsonb_agg(to_jsonb(x) order by x.path_id, x.ord), '[]') from path_nodes x),
    'sec_titles', (select coalesce(jsonb_object_agg(source_id, t), '{}') from (select source_id, jsonb_object_agg(sec, title) t from sec_titles group by source_id) y)
  ) $$;
grant execute on function export_bundle() to anon, authenticated;
