-- Schema v1: users, items, outfit requests, outfits and append-only feedback events.
-- Rules mirror docs/api.md. Every user-owned table carries user_sub and an index on it.

CREATE EXTENSION IF NOT EXISTS vector;

-- 1 to 5 colors, each lowercase #rrggbb, no NULL entries.
CREATE FUNCTION closet_valid_colors(c text[]) RETURNS boolean
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
  SELECT cardinality(c) BETWEEN 1 AND 5
     AND array_ndims(c) = 1
     AND NOT EXISTS (
       SELECT 1 FROM unnest(c) AS x WHERE x IS NULL OR x !~ '^#[0-9a-f]{6}$'
     )
$$;

CREATE TABLE users (
  sub        text PRIMARY KEY CHECK (length(sub) BETWEEN 1 AND 128),
  email      text NULL CHECK (email IS NULL OR length(email) <= 320),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE items (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_sub     text NOT NULL REFERENCES users (sub) ON DELETE CASCADE,
  name         text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  category     text NOT NULL
               CHECK (category IN ('top', 'bottom', 'dress', 'outerwear', 'shoes', 'accessory')),
  colors       text[] NOT NULL CHECK (closet_valid_colors(colors)),
  warmth       smallint NOT NULL CHECK (warmth BETWEEN 1 AND 5),
  formality    smallint NOT NULL CHECK (formality BETWEEN 1 AND 5),
  brand        text NULL CHECK (brand IS NULL OR length(brand) <= 60),
  source_url   text NULL
               CHECK (source_url IS NULL OR (source_url ~ '^https://' AND length(source_url) <= 2048)),
  image_key    text NULL
               CHECK (image_key IS NULL OR (image_key LIKE 'uploads/%' AND length(image_key) <= 1024)),
  availability text NOT NULL DEFAULT 'available'
               CHECK (availability IN ('available', 'laundry', 'unavailable')),
  tag_source   text NOT NULL DEFAULT 'manual' CHECK (tag_source IN ('manual', 'link', 'photo')),
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX items_user_created_idx ON items (user_sub, created_at DESC);
CREATE INDEX items_user_availability_idx ON items (user_sub, availability);

CREATE TABLE outfit_requests (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_sub       text NOT NULL REFERENCES users (sub) ON DELETE CASCADE,
  weather        jsonb NULL,
  occasion       text NULL CHECK (occasion IS NULL OR length(occasion) <= 40),
  note           text NULL CHECK (note IS NULL OR length(note) <= 200),
  model          text NULL CHECK (model IS NULL OR length(model) <= 100),
  prompt_version text NULL CHECK (prompt_version IS NULL OR length(prompt_version) <= 40),
  latency_ms     integer NULL CHECK (latency_ms IS NULL OR latency_ms >= 0),
  cost_usd       numeric(10, 6) NULL CHECK (cost_usd IS NULL OR cost_usd >= 0),
  fallback_used  boolean NOT NULL DEFAULT false,
  created_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, user_sub)
);
CREATE INDEX outfit_requests_user_created_idx ON outfit_requests (user_sub, created_at DESC);

CREATE TABLE outfits (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id uuid NOT NULL,
  user_sub   text NOT NULL REFERENCES users (sub) ON DELETE CASCADE,
  position   smallint NOT NULL CHECK (position BETWEEN 1 AND 10),
  item_ids   uuid[] NOT NULL CHECK (cardinality(item_ids) BETWEEN 1 AND 10),
  reason     text NULL CHECK (reason IS NULL OR length(reason) <= 1000),
  saved      boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, user_sub),
  UNIQUE (request_id, position),
  -- An outfit belongs to the same user as its request.
  FOREIGN KEY (request_id, user_sub)
    REFERENCES outfit_requests (id, user_sub) ON DELETE CASCADE
);
CREATE INDEX outfits_user_created_idx ON outfits (user_sub, created_at DESC);
CREATE INDEX outfits_user_saved_idx ON outfits (user_sub, created_at DESC) WHERE saved;

CREATE TABLE events (
  id              bigserial PRIMARY KEY,
  user_sub        text NOT NULL REFERENCES users (sub) ON DELETE CASCADE,
  client_event_id uuid NOT NULL UNIQUE,
  type            text NOT NULL CHECK (type IN ('save', 'unsave', 'reject', 'wore')),
  outfit_id       uuid NOT NULL,
  reason          text NULL CHECK (reason IS NULL OR length(reason) <= 200),
  created_at      timestamptz NOT NULL DEFAULT now(),
  -- An event can only point at the same user's outfit.
  FOREIGN KEY (outfit_id, user_sub) REFERENCES outfits (id, user_sub) ON DELETE CASCADE
);
CREATE INDEX events_user_created_idx ON events (user_sub, created_at DESC);
CREATE INDEX events_outfit_idx ON events (outfit_id);

-- Append-only: rows may be inserted (and removed by cascades), never changed.
CREATE FUNCTION events_block_update() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'events is append-only';
END
$$;
CREATE TRIGGER events_no_update BEFORE UPDATE ON events
  FOR EACH ROW EXECUTE FUNCTION events_block_update();
