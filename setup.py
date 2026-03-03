from setuptools import setup

APP = ['app.py']
DATA_FILES = [('', ['server.py'])]
OPTIONS = {
    'argv_emulation': True,
    'plist': {
        'CFBundleName': 'PodcastApp',
        'CFBundleIdentifier': 'com.alex.podhostgui',
        'LSUIElement': True,
    },
    'packages': ['rumps', 'fastapi', 'uvicorn', 'mutagen', 'feedgen', 'starlette', 'anyio', 'h11'],
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)
