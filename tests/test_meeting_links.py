from check_links import legistar_meeting_link_warnings

G = "920296E4-80BE-4CA2-A78F-32C5EFCF78AF"


def test_legid_meeting_link_warns():
    url = f"https://sanjose.legistar.com/MeetingDetail.aspx?LEGID=8126&GID=317&G={G}"
    assert legistar_meeting_link_warnings(url)


def test_id_guid_meeting_link_passes():
    url = f"https://sanjose.legistar.com/MeetingDetail.aspx?ID=1427104&GUID=66FA99F3-7A7A-4CC3-AF10-7E28B31FC823&G={G}"
    assert legistar_meeting_link_warnings(url) == []


def test_other_links_ignored():
    assert legistar_meeting_link_warnings("https://sanjose.legistar.com/Calendar.aspx") == []


def test_request_url_reencodes_decoded_spaces_and_accents():
    from check_links import request_url

    url = "https://x.com/intent/post?text=San José Council&url=https://thesanjosesource.com/brief/6/"
    encoded = request_url(url)
    assert " " not in encoded and "é" not in encoded
    assert encoded.startswith("https://x.com/intent/post?text=San%20Jos%C3%A9%20Council&url=")


def test_request_url_keeps_existing_escapes():
    from check_links import request_url

    assert request_url("https://a.org/x%20y?q=1") == "https://a.org/x%20y?q=1"
