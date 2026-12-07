import sys
sys.path.insert(0, r'C:\Users\Admin\Desktop\vedio conveter\backend')
from ai.language_registry import SUPPORTED_LANGUAGES, check_translation_support, check_tts_support

print('Languages count:', len(SUPPORTED_LANGUAGES))
for lang in SUPPORTED_LANGUAGES:
    print('  %s: %s' % (lang['code'], lang['name']))

print()
print('Translation support:')
print('  en->hi:', check_translation_support('en', 'hi'))
print('  en->pa:', check_translation_support('en', 'pa'))
print('  en->es:', check_translation_support('en', 'es'))
print('  en->fr:', check_translation_support('en', 'fr'))
print('  en->de:', check_translation_support('en', 'de'))
print('  en->ja:', check_translation_support('en', 'ja'))
print('  en->ar:', check_translation_support('en', 'ar'))

print()
print('TTS support:')
for lang_code in ['en', 'hi', 'pa', 'es', 'fr', 'de', 'ja', 'ar']:
    print('  TTS %s:' % lang_code, check_tts_support(lang_code))
