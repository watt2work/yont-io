// A small arithmetic grammar. Only its variables and numeric functions can be evaluated.
type Term = (values: number[]) => number
const functions: Record<string, [number, (...args: number[]) => number]> = {
  abs: [1, Math.abs],
  sqrt: [1, Math.sqrt],
  log: [1, Math.log],
  exp: [1, Math.exp],
  min: [2, Math.min],
  max: [2, Math.max],
  round: [1, Math.round],
  sin: [1, Math.sin],
  cos: [1, Math.cos],
  clamp: [3, (a, min, max) => Math.max(min, Math.min(max, a))],
}
export function formula(source: string, count: number): Term {
  if (!source.trim() || source.length > 320) throw Error('formula')
  const tokens = source.match(/(?:\d*\.\d+|\d+\.?\d*)(?:e[+-]?\d+)?|[a-zA-Z]+|[^\s]/gi) || []
  let pos = 0
  function expect(token: string) {
    if (tokens[pos++] !== token) throw Error('formula')
  }
  function atom(): Term {
    const token = tokens[pos++]
    if (token === '(') {
      const inner = expression()
      expect(')')
      return inner
    }
    if (['A', 'B', 'C'].includes(token)) {
      const index = token.charCodeAt(0) - 65
      if (index >= count) throw Error('variable')
      return (v) => v[index]
    }
    if (token && Object.hasOwn(functions, token)) {
      const [arity, fn] = functions[token]
      expect('(')
      const args = [expression()]
      while (tokens[pos] === ',') {
        pos++
        args.push(expression())
      }
      expect(')')
      if (arity !== args.length) throw Error('arity')
      return (v) => fn(...args.map((arg) => arg(v)))
    }
    const n = Number(token)
    if (!Number.isFinite(n)) throw Error('formula')
    return () => n
  }
  function factor(): Term {
    if (tokens[pos] === '-' || tokens[pos] === '+') {
      const sign = tokens[pos++] === '-' ? -1 : 1,
        operand = factor()
      return (v) => sign * operand(v)
    }
    const left = atom()
    if (tokens[pos] !== '^') return left
    pos++
    const right = factor()
    return (v) => left(v) ** right(v)
  }
  function product(): Term {
    let left = factor()
    while (['*', '/'].includes(tokens[pos])) {
      const op = tokens[pos++],
        prev = left,
        right = factor()
      left = op === '*' ? (v) => prev(v) * right(v) : (v) => prev(v) / right(v)
    }
    return left
  }
  function expression(): Term {
    let left = product()
    while (['+', '-'].includes(tokens[pos])) {
      const op = tokens[pos++],
        prev = left,
        right = product()
      left = op === '+' ? (v) => prev(v) + right(v) : (v) => prev(v) - right(v)
    }
    return left
  }
  const term = expression()
  if (pos !== tokens.length) throw Error('formula')
  return term
}
