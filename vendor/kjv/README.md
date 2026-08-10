# King James Version

The English verse text is the public-domain Authorized King James Version,
standardized 1769 text, from the `eng-kjv2006` USFM distribution at
[eBible.org](https://ebible.org/Scriptures/eng-kjv2006_usfm.zip).

The source archive is not duplicated in this repository. After generating the
bilingual commentary data, add the English verses with:

```bash
python3 tools/add_kjv_verses.py --archive /path/to/eng-kjv2006_usfm.zip
```

The KJV has 31,102 verses. The Portuguese source has 31,103 because Revelation
12:18 is numbered as a separate verse there; the KJV incorporates the related
sentence into Revelation 13:1. The English interface therefore hides the empty
Revelation 12:18 slot.
