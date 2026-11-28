import test from 'node:test'
import assert from 'node:assert/strict'
import { filterKnowledgeArticles, knowledgeArticleHref, parseKnowledgeArticleLink } from './knowledge-ui.js'

const catalogue = {
  articles: [
    { article_id: 'principal-interest-and-apr', category_id: 'borrowing', title: 'Principal, interest and APR', summary: 'Loan costs', keywords: ['repayment', 'rate'] },
    { article_id: 'savings-and-liquidity', category_id: 'money', title: 'Savings and liquidity', summary: 'Emergency reserves', keywords: ['interest'] },
  ],
}

test('Knowledge deep links accept only stable safe article slugs', () => {
  assert.equal(knowledgeArticleHref('principal-interest-and-apr'), '/?workspace=Knowledge&article=principal-interest-and-apr')
  assert.equal(knowledgeArticleHref('../payments'), null)
  assert.deepEqual(parseKnowledgeArticleLink('[Read more: APR](/?workspace=Knowledge&article=principal-interest-and-apr)'), {
    label: 'Read more: APR', articleId: 'principal-interest-and-apr', href: '/?workspace=Knowledge&article=principal-interest-and-apr',
  })
  assert.equal(parseKnowledgeArticleLink('[External](https://example.com)'), null)
})

test('Knowledge search filters by category and authored metadata', () => {
  assert.deepEqual(filterKnowledgeArticles(catalogue, { categoryId: 'borrowing' }).map((item) => item.article_id), ['principal-interest-and-apr'])
  assert.deepEqual(filterKnowledgeArticles(catalogue, { query: 'emergency' }).map((item) => item.article_id), ['savings-and-liquidity'])
})
