import { useState, type FormEvent } from 'react'
import './AssistantPanel.css'
import { ASSISTANT_API_BASE } from './lib/constants'
import ReactMarkdown from 'react-markdown'

type ToolCall = {
  tool: string
  arguments: Record<string, unknown>
  result: unknown
}

type AssistantResponse = {
  answer: string
  tool_calls: ToolCall[]
}

export default function AssistantPanel() {
  const [question, setQuestion] = useState('')
  const [response, setResponse] = useState<AssistantResponse | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!question.trim() || loading) return

    setLoading(true)
    setError('')
    setResponse(null)

    try {
      const params = new URLSearchParams({ q: question.trim() })
      const result = await fetch(
        `${ASSISTANT_API_BASE}/assistant?${params.toString()}`
      )
      const data = await result.json()

      if (!result.ok) {
        throw new Error(data.detail || 'The assistant request failed.')
      }

      setResponse(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to contact the assistant.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="assistant-panel">
      <h2>Crypto AI Assistant</h2>
      <p>Ask questions about cryptocurrency prices and market performance.</p>

      <form className="assistant-form" onSubmit={ask}>
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Which coins gained the most this week?"
          maxLength={500}
          aria-label="Ask the crypto assistant"
        />
        <button type="submit" disabled={loading || !question.trim()}>
          {loading ? 'Thinking…' : 'Ask'}
        </button>
      </form>

      {error && <p className="assistant-error">{error}</p>}

      {response && (
        <div className="assistant-response">
          <h3>Answer</h3>
          <div className="assistant-answer">
            <ReactMarkdown>{response.answer}</ReactMarkdown>
          </div>
          {response.tool_calls.length > 0 && (
            <details>
              <summary>Tools used ({response.tool_calls.length})</summary>
              {response.tool_calls.map((call, index) => (
                <div className="assistant-tool" key={`${call.tool}-${index}`}>
                  <strong>{call.tool}</strong>
                  <pre>{JSON.stringify(call.result, null, 2)}</pre>
                </div>
              ))}
            </details>
          )}
        </div>
      )}
    </section>
  )
}
