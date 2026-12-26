"""Reuse assessment. Deliberately plain code: a language model never decides whether footage may be used.

status:
  allowed              the stated licence permits commercial use and editing (still to be checked by the owner)
  permission_required  no licence that allows it: usable only with the creator's recorded written permission
  prohibited           the licence forbids commercial use or editing (also usable only with separate permission)
"""
from __future__ import annotations

import re

# Sources where the uploader chooses the licence label themselves, so the label alone proves little.
UPLOADER_ASSERTED = {"internet_archive", "youtube", "wikimedia"}
# Titles that look like a copy of commercial TV or film, whatever licence the uploader typed in.
COPIED = re.compile(r"\b(vhs|dvd(rip)?|blu-?ray|web-?rip|tv[ -]?rip|episodes?|season \d+|s\d+e\d+|full (movie|series|film)|"
                    r"complete (series|collection|season)|marathon|nickelodeon|disney|cartoon network)\b", re.I)


def assess(provider: str, license_name: str = "", license_url: str = "", creator: str = "", title: str = "") -> dict:
    name, url = (license_name or "").strip().lower(), (license_url or "").strip().lower()
    text = f"{name} {url}"
    out = {"status": "permission_required", "license": "unknown", "commercial_use": False, "modification": False,
           "share_alike": False, "attribution_required": False, "restrictions": [], "warnings": []}

    def allow(lic, attribution=False, share_alike=False):
        out.update(status="allowed", license=lic, commercial_use=True, modification=True,
                   attribution_required=attribution, share_alike=share_alike)

    m = re.search(r"licenses/(by(?:-nc)?(?:-nd|-sa)?)/", url) or re.search(r"\bcc[ -](by(?:[ -]nc)?(?:[ -](?:nd|sa))?)\b", name)
    code = m.group(1).replace(" ", "-") if m else ""
    if provider == "pexels":
        allow("Pexels License")
        out["restrictions"].append("Do not redistribute the clip unaltered or imply that people in it endorse anything.")
    elif provider == "pixabay":
        allow("Pixabay Content License")
        out["restrictions"].append("Do not redistribute the clip unaltered.")
    elif provider == "coverr" and name == "coverr premium":
        out["license"] = "Coverr Premium"
        out["restrictions"].append("Premium clip: needs a paid Coverr licence.")
    elif provider == "coverr":
        allow("Coverr License", attribution=True)
        out["restrictions"].append("Do not sell the clip as it is or register it with YouTube Content ID. Brands shown are not licensed.")
    elif "-nc" in code or "-nd" in code:
        out.update(status="prohibited", license="CC " + code.upper(), attribution_required=True,
                   commercial_use="-nc" not in code, modification="-nd" not in code)
        out["restrictions"].append("Non-commercial and/or no-derivatives: not usable in an edited, monetised video.")
    elif code == "by-sa":
        allow("CC BY-SA", attribution=True, share_alike=True)
        out["restrictions"].append("Share-alike: the finished video must be offered under CC BY-SA too.")
    elif code == "by":
        allow("CC BY", attribution=True)
    elif "publicdomain/zero" in text or re.search(r"\bcc0\b", name):
        allow("CC0")
    elif "publicdomain" in text or name in ("public domain", "pd") or name.startswith("pd-"):
        allow("Public domain")
    elif provider == "youtube" and name == "creativecommon":
        allow("CC BY", attribution=True)
    if out["status"] == "allowed" and provider == "internet_archive" and COPIED.search(title):
        out.update(status="permission_required", commercial_use=False, modification=False)
        out["warnings"].append("The title looks like a copy of commercial TV or film, so the uploader's licence label is not trusted.")
    if out["status"] == "allowed":
        if provider in UPLOADER_ASSERTED:
            out["warnings"].append("The licence label was set by the uploader. Check the source page: did they make this video or hold the rights?")
        out["warnings"].append("A copyright licence does not clear the privacy of identifiable people.")
        if out["attribution_required"] and not creator:
            out["warnings"].append("Attribution is required but no creator is named; find the name on the source page.")
    return out


def downloadable(provider_downloads: bool, license_name: str) -> bool:
    """Whether the studio itself can fetch the file (not whether it may be used)."""
    return provider_downloads and license_name != "Coverr Premium"


def acquisition(provider: str, provider_downloads: bool, verdict: dict, license_name: str = "",
                permitted: bool = False) -> dict:
    """The gate between finding a clip and using it: whether it is blocked, why, and what would resolve that."""
    def blocked(why, to_resolve):
        return {"blocked": True, "why": why, "to_resolve": to_resolve}
    ask = "Ask the creator for written permission, record it, and confirm it in the dashboard. Or choose another clip."
    if license_name == "Coverr Premium":
        return blocked("This is a Coverr premium clip: it needs a paid Coverr licence.",
                       "Buy it on coverr.co, download the file, and import it with your purchase recorded. Or choose another clip.")
    if not provider_downloads:
        return blocked(f"{provider} does not allow downloading.",
                       "Ask the creator for the original file and written permission, then import it here. Or choose another clip.")
    if permitted or verdict.get("status") == "allowed":
        return {"blocked": False, "why": "", "to_resolve": ""}
    # Not blocked, but said plainly: the owner decides, and the credit line is still added where one is owed.
    if verdict.get("status") == "prohibited":
        return {"blocked": False, "why": f"Its licence ({verdict.get('license') or license_name}) does not allow commercial use or editing.", "to_resolve": ask}
    return {"blocked": False, "why": "No licence was found that allows this use.", "to_resolve": ask}


def credit_line(title: str, creator: str, license_name: str, source_url: str) -> str:
    if license_name == "Coverr License":            # what Coverr's free plan asks for in a video's description
        return "Videos by Coverr (coverr.co)"
    who = creator or "unknown creator"
    return f'"{title}" by {who} ({license_name}) {source_url}'.strip()


def permission_request(title: str, creator: str, source_url: str, brand: str) -> str:
    return (f"Hi {creator or 'there'},\n\nI make short storytelling videos for {brand}. I'd love to feature your video "
            f"\"{title}\" ({source_url}).\n\nMay I have your permission to download it, edit it (trim, add narration and "
            "captions) and publish it on YouTube, including on a monetised channel? I will credit you by name and link "
            "to your original.\n\nIf yes, please reply confirming that you filmed it or own the rights, that the people "
            "in it are happy to be shown, and send me the original file if you can. If not, no problem at all.\n\nThank you!")
