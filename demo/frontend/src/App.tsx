import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, type Example, type Health, type Provision, type Result } from './api'
import ResultCard from './ResultCard'
import Timeline from './Timeline'

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [examples, setExamples] = useState<Example[]>([])
  const [picked, setPicked] = useState<Example | null>(null)
  const [question, setQuestion] = useState('')
  const [dates, setDates] = useState(['', ''])
  const [results, setResults] = useState<Result[]>([])
  const [baseline, setBaseline] = useState<Result[]>([])
  const [compare, setCompare] = useState(false)
  const [provision, setProvision] = useState<Provision | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const turn = useRef(0) // bỏ qua kết quả của yêu cầu cũ khi người dùng đã chọn câu khác

  useEffect(() => {
    api.examples().then(setExamples).catch(e => setError(e.message))
    let timer: number
    const poll = () => api.health()
      .then(h => { setHealth(h); if (!h.ready && !h.error) timer = window.setTimeout(poll, 3000) })
      .catch(() => { setHealth(null); timer = window.setTimeout(poll, 3000) })
    poll()
    return () => clearTimeout(timer)
  }, [])

  async function show(work: (mine: () => boolean) => Promise<void>) {
    const id = ++turn.current
    const mine = () => id === turn.current
    setBusy(true); setError(''); setResults([]); setBaseline([]); setProvision(null)
    try { await work(mine) } catch (e) { if (mine()) setError((e as Error).message) }
    if (mine()) setBusy(false)
  }

  function pick(e: Example) {
    setPicked(e); setQuestion(e.question); setDates(e.dates)
    show(async mine => {
      const [ours, theirs, history] = await Promise.all([
        Promise.all(e.dates.map(d => api.saved(e.lineage_id, d, 'vilexgraph'))),
        Promise.all(e.dates.map(d => api.saved(e.lineage_id, d, 'hybrid'))),
        api.provision(e.lineage_id),
      ])
      if (mine()) { setResults(ours); setBaseline(theirs); setProvision(history) }
    })
  }

  function ask(event: FormEvent) {
    event.preventDefault()
    const wanted = [...new Set(dates.filter(Boolean))].sort()
    setDates([wanted[0], wanted[1] ?? ''])
    show(async mine => {
      const done: Result[] = []
      for (const d of wanted) {
        const result = await api.ask(question, d)
        if (!mine()) return
        done.push(result)
        setResults([...done])
      }
      const id = done.flatMap(r => r.evidence).find(e => e.cited && e.provision_id)?.provision_id
      if (id) {
        const history = await api.provision(id).catch(() => null) // câu trả lời vẫn dùng được khi thiếu lịch sử
        if (mine()) setProvision(history)
      }
    })
  }

  const live = results[0]?.source === 'live'
  const cards = (list: Result[]) => (
    <div className="columns">
      {list.map((r, i) => <ResultCard key={r.system + r.as_of} result={r} side={i} other={list[1 - i]?.answer} />)}
    </div>
  )

  return (
    <>
      <header className="top">
        <div>
          <h1>ViLexGraph</h1>
          <p>Hỏi đáp pháp luật Việt Nam theo ngày áp dụng</p>
        </div>
        <p className={`status ${health?.ready ? 'ready' : ''}`} role="status">
          {!health ? 'Chưa kết nối được máy chủ' : health.error ? 'Không nạp được dữ liệu truy xuất'
            : health.ready ? 'Sẵn sàng trả lời câu hỏi mới' : 'Đang nạp dữ liệu truy xuất'}
        </p>
      </header>
      <main>
        <aside>
          <form onSubmit={ask}>
            <label htmlFor="question">Câu hỏi</label>
            <textarea id="question" required minLength={5} maxLength={1000} rows={6} value={question}
              onChange={e => { setQuestion(e.target.value); setPicked(null) }} />
            <div className="dates">
              {['Ngày áp dụng', 'Ngày so sánh'].map((name, i) => (
                <label key={name}>{name}
                  <input type="date" required={i === 0} value={dates[i]}
                    onChange={e => setDates(dates.map((d, j) => (j === i ? e.target.value : d)))} />
                </label>
              ))}
            </div>
            <button className="primary" disabled={busy || !health?.ready}>{busy ? 'Đang xử lý' : 'Hỏi trực tiếp'}</button>
          </form>
          <h2>Câu hỏi mẫu</h2>
          <ul className="examples">
            {examples.map(e => (
              <li key={e.lineage_id}>
                <button aria-pressed={picked?.lineage_id === e.lineage_id} onClick={() => pick(e)}>
                  <b>{e.title}</b><small>{e.group}</small>
                </button>
              </li>
            ))}
          </ul>
        </aside>
        <div className="output" aria-live="polite" aria-busy={busy}>
          {error && <p className="error" role="alert">{error}</p>}
          {!results.length && !busy && !error && (
            <p className="empty">Chọn một câu hỏi mẫu để xem kết quả đã lưu, hoặc nhập câu hỏi và ngày áp dụng để hỏi trực tiếp.</p>
          )}
          {provision && <Timeline provision={provision} dates={results.map(r => r.as_of)} />}
          {results.length > 0 && (
            <section>
              <div className="heading">
                <h2>Câu trả lời của ViLexGraph</h2>
                <small>{live ? `Kết quả chạy trực tiếp bằng ${health?.model}` : 'Kết quả đã lưu từ lượt thực nghiệm r1'}</small>
              </div>
              {cards(results)}
            </section>
          )}
          {busy && <p className="empty">{results.length ? 'Đang trả lời cho ngày tiếp theo.' : 'Đang truy xuất căn cứ và sinh câu trả lời.'}</p>}
          {baseline.length > 0 && (
            <section>
              <label className="toggle">
                <input type="checkbox" checked={compare} onChange={e => setCompare(e.target.checked)} />
                So sánh với Hybrid RAG, hệ không xét hiệu lực
              </label>
              {compare && cards(baseline)}
            </section>
          )}
        </div>
      </main>
    </>
  )
}
