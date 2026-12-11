"""Collect licenses from wheel metadata and native libraries in installed wheels."""
from importlib.metadata import distributions
from pathlib import Path
import re
import shutil

destination = Path('dist/WOLF-PDF-Studio/ThirdParty')
destination.mkdir(parents=True, exist_ok=True)
inventory = []
for package in sorted(distributions(), key=lambda item: item.metadata['Name'].lower()):
    name = package.metadata['Name']
    license_name = package.metadata.get('License-Expression') or package.metadata.get('License')
    inventory.append(f'{name} {package.version}: {license_name or "See bundled notices"}')
    for index, location in enumerate(package.files or ()):
        if not re.search(r'licen[sc]e|copyright|notice|copying', str(location), re.I):
            continue
        source = Path(package.locate_file(location))
        if not source.is_file() or source.suffix in ('.py', '.pyc', '.pyd', '.dll'):
            continue
        target = destination / name / f'{index:03d}-{source.name}'
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, target)
(destination / 'Inventory.txt').write_text('\n'.join(inventory), encoding='utf-8')
