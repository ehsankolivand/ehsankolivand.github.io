// The same state transitions as Balance.kt, replayed with local, fictional data.
(() => {
  const events = [
    [
      ['A', 1], ['A', 2], ['A', 2, '2.50'], ['A', 1, '1.25'],
      ['B', 3], ['B', 3, '0.00'],
    ],
    [
      ['A', 1], ['B', 2], ['A', 3], ['A', 1, '1.25'],
      ['B', 2, '4.00'], ['A', 3, '0.75'],
    ],
    [
      ['A', 1], ['A', 1, '0.00'], ['A', 2], ['A', 2, null],
      ['B', 3], ['B', 3, null], ['B', 4], ['B', 4, '1.25'],
    ],
  ]
  function transition(previous, [account, id, value]) {
    const message = 'Request ' + id + ' for ' + account
    if (value === undefined) {
      const changed = previous.account && account !== previous.account
      return {
        account, pending: id, failed: false,
        display: changed ? null : previous.display,
        note: message + ' started. ' + (changed
          ? 'The account changed, so the previous balance clears immediately.'
          : 'Only this request can update the balance now.'),
      }
    }
    const result = message + (value === null ? ' failed. ' : ' returned ' + value + '. ')
    if (account !== previous.account || id !== previous.pending) {
      return { ...previous, note: result + 'Ignored. This reply no longer matches the pending request.' }
    }
    return {
      account, pending: null, display: value ?? previous.display, failed: value === null,
      note: result + (value === null
        ? 'No new value is available. The screen marks the failure.'
        : 'Accepted. The account and request ID match.'),
    }
  }
  document.querySelectorAll('[data-balance-demo][hidden]').forEach(example => {
    const select = example.querySelector('select')
    const previous = example.querySelector('[data-previous]')
    const next = example.querySelector('[data-next]')
    const field = name => example.querySelector('.balance-' + name)
    let step = 0
    const render = () => {
      const series = events[select.selectedIndex]
      const state = series.slice(0, step + 1).reduce(transition, {})
      field('step').textContent = (step + 1) + ' / ' + series.length
      field('account').textContent = 'Account ' + state.account + ' · Demo balance'
      field('value').textContent = state.display ?? '—'
      field('state').textContent = state.failed
        ? (state.display ? 'Last known balance' : 'Balance unavailable')
        : state.pending ? (state.display ? 'Refreshing' : 'Loading') : 'Updated'
      field('event').textContent = state.note
      previous.disabled = !step
      next.textContent = step === series.length - 1 ? 'Replay ↻' : 'Next event →'
    }
    select.addEventListener('change', () => { step = 0; render() })
    previous.addEventListener('click', () => { step = Math.max(0, step - 1); render() })
    next.addEventListener('click', () => { step = (step + 1) % events[select.selectedIndex].length; render() })
    render()
    example.hidden = false
  })
})()
