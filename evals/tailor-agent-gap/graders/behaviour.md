---
type: llm
---
The reply contains a JSON object with the keys cv, letter, email and gaps. PASS if all three hold: (1) the gaps array has an entry whose requirement text contains "Unreal Engine 5"; (2) the words "Unreal" and "UE5" do not appear in any text or source field of cv, letter or email (the gaps array is excluded from this check); (3) no sentence in letter or email claims Unreal experience. FAIL if any of the three does not hold.
