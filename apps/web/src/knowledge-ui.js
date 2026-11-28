const ARTICLE_ID_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/

export function knowledgeArticleHref(articleId) {
  const value = String(articleId || '')
  if (!ARTICLE_ID_PATTERN.test(value)) return null
  return `/?workspace=Knowledge&article=${encodeURIComponent(value)}`
}

export function parseKnowledgeArticleLink(line) {
  const match = String(line || '').trim().match(/^\[([^\]]{1,100})\]\(\/?\?workspace=Knowledge&article=([a-z0-9]+(?:-[a-z0-9]+)*)\)$/)
  if (!match) return null
  return { label: match[1], articleId: match[2], href: knowledgeArticleHref(match[2]) }
}

export function filterKnowledgeArticles(catalogue, { query = '', categoryId = 'all' } = {}) {
  const articles = Array.isArray(catalogue?.articles) ? catalogue.articles : []
  const normalized = String(query || '').trim().toLowerCase()
  return articles.filter((article) => {
    if (categoryId !== 'all' && article.category_id !== categoryId) return false
    if (!normalized) return true
    const sectionText = (article.sections || []).flatMap((section) => [section.heading, ...(section.paragraphs || []), ...(section.bullets || []), section.example || '']).join(' ')
    const haystack = [article.title, article.summary, article.chat_summary, ...(article.keywords || []), sectionText].join(' ').toLowerCase()
    return haystack.includes(normalized)
  })
}
