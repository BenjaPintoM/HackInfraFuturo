alter table public.tickets
  add column if not exists closed_at timestamptz;

create index if not exists idx_tickets_closed_at
  on public.tickets (closed_at desc)
  where closed_at is not null;
