(() => {
  const format = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })
  document.querySelectorAll('[data-token-calc][hidden]').forEach(form => {
    const field = name => form.elements.namedItem(name)
    const result = form.querySelector('.token-result')
    function update() {
      const goal = field('goal').valueAsNumber
      form.querySelector('.token-target span').textContent = goal + '%'
      if (!form.checkValidity()) {
        result.textContent = 'Enter positive totals and a nonnegative amount to remove. The limit is one billion tokens per field.'
        return
      }
      const baseline = field('baseline').valueAsNumber
      const total = field('total').valueAsNumber
      const payload = field('payload').valueAsNumber
      if (payload > total) {
        result.textContent = 'Removable tokens cannot exceed the total with your tool.'
        return
      }
      // The best-case total removes the whole payload and keeps call count fixed.
      const floor = total - payload
      const change = 100 * (baseline - floor) / baseline
      const gap = floor - baseline * (100 - goal) / 100
      const headline = document.createElement('strong')
      headline.textContent = format.format(floor) + ' tokens'
      const direction = Math.abs(change) < 0.000001 ? 'equal to baseline' :
        (Math.abs(change) < 0.05 ? 'under 0.1' : format.format(Math.abs(change))) +
        (change < 0 ? '% above baseline' : '% below baseline')
      const outcome = gap > 0.000001 ?
        'You would still need to remove ' + (gap < 0.05 ? 'less than 0.1' : format.format(gap)) + ' tokens to hit the target.' :
        'This could meet the target if the number of calls stays the same.'
      result.replaceChildren(headline, 'Best case, ' + direction + '. ' + outcome)
    }
    form.addEventListener('input', update)
    form.addEventListener('submit', event => event.preventDefault())
    form.querySelector('button').addEventListener('click', () => {
      form.reset()
      update()
    })
    update()
    form.hidden = false
  })
})()
