import type { ScriptureRef, SpeakerInput } from '../types'

export const BIBLE_VERSIONS: { code: string; label: string }[] = [
  { code: 'NIV', label: 'NIV: New International Version' },
  { code: 'ESV', label: 'ESV: English Standard Version' },
  { code: 'NLT', label: 'NLT: New Living Translation' },
  { code: 'NKJV', label: 'NKJV: New King James Version' },
  { code: 'KJV', label: 'KJV: King James Version' },
  { code: 'CSB', label: 'CSB: Christian Standard Bible' },
  { code: 'NASB', label: 'NASB: New American Standard Bible' },
  { code: 'NRSV', label: 'NRSV: New Revised Standard Version' },
  { code: 'MSG', label: 'MSG: The Message' },
  { code: 'AMP', label: 'AMP: Amplified Bible' },
  { code: 'NIRV', label: "NIRV: New International Reader's Version" },
  { code: 'NIVUK', label: 'NIVUK: New International Version - UK' },
  { code: 'NET', label: 'NET: New English Translation' },
  { code: 'RSV', label: 'RSV: Revised Standard Version' },
  { code: 'CEV', label: 'CEV: Contemporary English Version' },
  { code: 'GNT', label: 'GNT: Good News Translation' },
  { code: 'OJB', label: 'OJB: Orthodox Jewish Bible' },
]

export const BIBLE_BOOKS: string[] = [
  'Genesis',
  'Exodus',
  'Leviticus',
  'Numbers',
  'Deuteronomy',
  'Joshua',
  'Judges',
  'Ruth',
  '1 Samuel',
  '2 Samuel',
  '1 Kings',
  '2 Kings',
  '1 Chronicles',
  '2 Chronicles',
  'Ezra',
  'Nehemiah',
  'Esther',
  'Job',
  'Psalms',
  'Proverbs',
  'Ecclesiastes',
  'Song of Solomon',
  'Isaiah',
  'Jeremiah',
  'Lamentations',
  'Ezekiel',
  'Daniel',
  'Hosea',
  'Joel',
  'Amos',
  'Obadiah',
  'Jonah',
  'Micah',
  'Nahum',
  'Habakkuk',
  'Zephaniah',
  'Haggai',
  'Zechariah',
  'Malachi',
  'Matthew',
  'Mark',
  'Luke',
  'John',
  'Acts',
  'Romans',
  '1 Corinthians',
  '2 Corinthians',
  'Galatians',
  'Ephesians',
  'Philippians',
  'Colossians',
  '1 Thessalonians',
  '2 Thessalonians',
  '1 Timothy',
  '2 Timothy',
  'Titus',
  'Philemon',
  'Hebrews',
  'James',
  '1 Peter',
  '2 Peter',
  '1 John',
  '2 John',
  '3 John',
  'Jude',
  'Revelation',
]

export function formatSpeakerDisplay(name: string, title = ''): string {
  const cleanName = name.trim()
  const cleanTitle = title.trim()
  if (!cleanTitle) return cleanName
  if (!cleanName) return cleanTitle
  if (cleanName.toLowerCase().startsWith(`${cleanTitle.toLowerCase()} `)) {
    return cleanName
  }
  return `${cleanTitle} ${cleanName}`
}

export function formatSpeakersDisplay(speakers: Pick<SpeakerInput, 'name' | 'title'>[]): string {
  const names = speakers
    .map((s) => formatSpeakerDisplay(s.name, s.title))
    .filter(Boolean)
  if (names.length === 0) return ''
  if (names.length === 1) return names[0]
  if (names.length === 2) return `${names[0]} & ${names[1]}`
  return `${names.slice(0, -1).join(', ')} & ${names[names.length - 1]}`
}

export function formatScripturesYouTube(scriptures: ScriptureRef[]): string {
  return scriptures
    .map((ref) => {
      const book = ref.book.trim()
      const chapter = ref.chapter.trim()
      const verse = ref.verse.trim()
      if (!book || !chapter) return ''
      return verse ? `${book} ${chapter}:${verse}` : `${book} ${chapter}`
    })
    .filter(Boolean)
    .join('; ')
}
