"""Provision a dedicated bot's Google session interactively on its Linux host."""
import argparse
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--profile-dir', type=Path, required=True)
args = parser.parse_args()
os.umask(0o077)
profile = args.profile_dir.resolve()
profile.mkdir(parents=True,exist_ok=True,mode=0o700)
with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(str(profile),headless=False,chromium_sandbox=True,locale='en-US')
    page = context.pages[0] if context.pages else context.new_page()
    page.goto('https://meet.google.com',wait_until='domcontentloaded')
    print('Sign in manually using the dedicated SprintSide bot account. Set its visible name to SprintSide Recording Assistant.')
    input('After sign-in is complete, press Enter to save the session and close the browser. ')
    context.close()
