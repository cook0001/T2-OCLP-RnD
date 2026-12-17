"""
model_array.py: Apple T2 Mac model datasets.
"""


# Tahoe-dropped Intel Macs with the Apple T2 Security Chip (sole build targets).
T2TahoeDroppedMacs = [
    "iMacPro1,1",
    "MacBookAir8,1",
    "MacBookAir8,2",
    "MacBookAir9,1",
    "MacBookPro15,1",
    "MacBookPro15,2",
    "MacBookPro15,3",
    "MacBookPro15,4",
    "MacBookPro16,3",
    "Macmini8,1",
]

SupportedSMBIOS = list(T2TahoeDroppedMacs)

# Apple T2 Macs natively supported on macOS 26 Tahoe (not build targets).
T2NativeTahoeMacs = [
    "iMac20,1",
    "iMac20,2",
    "MacBookPro16,1",
    "MacBookPro16,2",
    "MacBookPro16,4",
    "MacPro7,1",
]

# Full list of Apple T2 Security Chip Macs (T8012 / iBridge2,*) for host identification.
T2Macs = sorted(set(T2TahoeDroppedMacs + T2NativeTahoeMacs))
