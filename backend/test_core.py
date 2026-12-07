import sys
import os

print("Python path before:", sys.path[:3])

# Add backend to path
backend_path = r'C:\Users\Admin\Desktop\vedio conveter\backend'
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

print("Python path after:", sys.path[:3])

# Force reimport
if 'ai' in sys.modules:
    del sys.modules['ai']
if 'ai.language_registry' in sys.modules:
    del sys.modules['ai.language_registry']

from ai.language_registry import SUPPORTED_LANGUAGES, check_translation_support, check_tts_support

print('Languages count:', len(SUPPORTED_LANGUAGES))
for lang in SUPPORTED_LANGUAGES:
    print(f"  {lang['code']}: {lang['name']}")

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
    print(f'  TTS {lang_code}:', check_tts_support(lang_code))