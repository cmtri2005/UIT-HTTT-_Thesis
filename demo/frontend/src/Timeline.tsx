import { day, type Provision } from './api'

const OPERATIONS: Record<string, string> = {
  amend: 'sửa đổi', repeal: 'bãi bỏ', supplement: 'bổ sung', replace: 'thay thế', correct: 'đính chính', suspend: 'tạm ngưng',
}

export default function Timeline({ provision, dates }: { provision: Provision; dates: string[] }) {
  const bounds = [...dates, ...provision.versions.flatMap(v => [...v.local, ...v.effective.flat()])]
    .filter((d): d is string => !!d).map(d => Date.parse(d))
  const from = Math.min(...bounds)
  const to = Math.max(...bounds) + (Math.max(...bounds) - from) * 0.12 + 86400e3 * 30
  const at = (iso: string | null) => (iso ? ((Date.parse(iso) - from) / (to - from)) * 100 : 100)
  const inherited = new Set(provision.versions.filter(v => v.ended_by === 'ancestor').map(v => v.effective.at(-1)![1]))
  const rows = provision.versions.flatMap(v => [
    ...(v.ended_by === 'ancestor' ? [{ v, name: `Phiên bản ${v.ordinal}, xét riêng`, spans: [v.local], muted: true }] : []),
    { v, name: `Phiên bản ${v.ordinal}`, spans: v.effective, muted: false },
  ])

  return (
    <section className="timeline" aria-label="Lịch sử hiệu lực">
      <h2>{provision.location}, {provision.law_id}</h2>
      <p className="muted">{provision.title}</p>
      <div className="chart">
        {rows.map(row => (
          <div className="row" key={row.name}>
            <span className="name">{row.name}</span>
            <div className="track">
              {row.spans.map(s => {
                const width = at(s[1]) - at(s[0])
                return (
                  <div key={s[0]} title={`${day(s[0])} – ${day(s[1]) || 'nay'}`}
                    className={`bar ${row.muted ? 'local' : `v${row.v.ordinal % 2}`} ${s[1] ? '' : 'open'}`}
                    style={{ left: `${at(s[0])}%`, width: `${width}%` }}>
                    {width > 22 && <span>{day(s[0])}{s[1] ? ` – ${day(s[1])}` : ' trở đi'}</span>}
                  </div>
                )
              })}
            </div>
          </div>
        ))}
        <div className="marks">
          {dates.map((d, i) => (
            <div className={`mark m${i}`} key={d} style={{ left: `${at(d)}%` }}><span>{day(d)}</span></div>
          ))}
        </div>
      </div>
      {provision.versions.some(v => v.ended_by === 'ancestor') && (
        <p>Không có lệnh nào nhắc riêng đến điều khoản này. Điều khoản hết hiệu lực vì cấp trên chứa nó bị bãi bỏ.</p>
      )}
      {provision.events.length > 0 && (
        <ul className="events">
          {provision.events.map(e => (
            <li key={e.actor_number + e.operation + e.effective_on}>
              {e.actor_number} {OPERATIONS[e.operation] ?? e.operation}{e.operation === 'repeal' && inherited.has(e.effective_on) && ' điều khoản cấp trên'}{e.effective_on && ` từ ${day(e.effective_on)}`}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
