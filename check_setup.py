"""Step D verification: proves your .env keys and token actually work.

Run:  python check_setup.py
"""
from config import require
import instagram

require("INSTAGRAM_APP_ID")
require("INSTAGRAM_APP_SECRET")
require("INSTAGRAM_ACCESS_TOKEN")

print("Keys found in .env — asking Instagram who you are...\n")

profile = instagram.get_profile()

print(f"  Username:   @{profile.get('username')}")
print(f"  Account:    {profile.get('account_type')}")
print(f"  Followers:  {profile.get('followers_count')}")
print(f"  Posts:      {profile.get('media_count')}")

print("\nToken works. It will now auto-renew weekly — you never touch it again.")
print("Next: python collect_metrics.py")
