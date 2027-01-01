import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import LiveWarnings from '../LiveWarnings'

const WARNING = { key: '1-2', label: 'car #1 and car #2', ttc: 0.8, seenAt: 0 }

it('says "No warnings" only while frames are being checked', () => {
  expect(renderToStaticMarkup(<LiveWarnings warnings={[]} detecting />)).toContain('No warnings')
  const idle = renderToStaticMarkup(<LiveWarnings warnings={[]} detecting={false} />)
  expect(idle).not.toContain('No warnings')
  expect(idle).toContain('Waiting for detection')
})

it('shows the most urgent warning', () => {
  const html = renderToStaticMarkup(<LiveWarnings warnings={[WARNING]} detecting />)
  expect(html).toContain('car #1 and car #2')
  expect(html).toContain('0.8s')
})
