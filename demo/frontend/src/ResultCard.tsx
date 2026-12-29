import { diffWords } from 'diff'
import { day, span, type Evidence, type Result } from './api'

const STATES = {
  in_force: 'Hệ thống trả lời: còn hiệu lực', expired: 'Hệ thống trả lời: hết hiệu lực', abstained: 'Không đủ căn cứ để trả lời', no_answer: 'Chưa sinh được câu trả lời',
}

function Answer({ text, other, side }: { text: string; other?: string; side: number }) {
  if (!other) return <>{text}</>
  const parts = side === 0 ? diffWords(text, other) : diffWords(other, text)
  // Hai câu trả lời khác nhau quá nhiều thì tô chỗ khác không giúp người đọc.
  const same = parts.filter(p => !p.added && !p.removed).reduce((n, p) => n + p.value.length, 0)
  if (same < Math.max(text.length, other.length) * 0.4) return <>{text}</>
  return <>{parts.filter(p => (side === 0 ? !p.added : !p.removed))
    .map((p, i) => (p.added || p.removed ? <mark key={i}>{p.value}</mark> : p.value))}</>
}

function Source({ e, open }: { e: Evidence; open: boolean }) {
  return (
    <details className="source" open={open}>
      <summary>
        <b>[{e.label}] {e.location}, {e.law_id}</b>
        <small>
          {e.ordinal ? `Phiên bản ${e.ordinal}` : e.kind === 'instruction' ? 'Lệnh' : 'Văn bản gốc'}
          {e.intervals.length > 0 && `, hiệu lực ${e.intervals.map(span).join('; ')}`}
        </small>
        {e.in_force === false && <small className="warn">Không có hiệu lực tại ngày áp dụng</small>}
      </summary>
      <p className="muted">{e.title}</p>
      <blockquote>{e.text}</blockquote>
    </details>
  )
}

function verified(v: Result['verification']) {
  if (!v || v.action === 'off') return 'Hệ thống này không kiểm tra trích dẫn.'
  if (v.action === 'pass') return `Đã kiểm tra ${v.checked} trích dẫn. Tất cả đều có hiệu lực tại ngày áp dụng.`
  if (v.action === 'regenerated') return 'Có trích dẫn không hợp lệ. Hệ thống đã sinh lại câu trả lời.'
  if (v.action === 'abstained') return 'Không còn trích dẫn hợp lệ nên hệ thống không đưa ra câu trả lời.'
  return 'Có trích dẫn cần xem lại.'
}

export default function ResultCard({ result, other, side }: { result: Result; other?: string; side: number }) {
  const cited = result.evidence.filter(e => e.cited)
  const rest = result.evidence.filter(e => !e.cited)
  return (
    <article className="card">
      <header>
        <h3 className={`date m${side}`}>{day(result.as_of)}</h3>
        <span className="state">{STATES[result.state]}</span>
      </header>
      <p className="answer">
        {result.answer ? <Answer text={result.answer} other={other} side={side} />
          : result.state === 'expired' ? 'Hệ thống xác định quy định được hỏi không còn hiệu lực tại ngày này.' : result.message}
      </p>
      {result.gold && (
        <p className="gold"><b>Đáp án chuẩn:</b> {result.gold.answerable ? result.gold.answer : 'Điều khoản được hỏi đã hết hiệu lực tại ngày này.'}</p>
      )}
      {cited.length > 0 && <><h4>Căn cứ được dẫn</h4>{cited.map(e => <Source key={e.unit_id} e={e} open={false} />)}</>}
      <p className="check">{verified(result.verification)}</p>
      {rest.length > 0 && (
        <details className="rest">
          <summary>Xem {rest.length} căn cứ khác đã truy xuất</summary>
          {rest.map(e => <Source key={e.unit_id} e={e} open={false} />)}
        </details>
      )}
    </article>
  )
}
