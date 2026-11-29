#!/usr/bin/env python3
"""Build the New Canaan page with the repo build.py. An empty town file skips the Greenburgh merge."""
import os, runpy, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with tempfile.NamedTemporaryFile('w', suffix='.json') as empty:
    empty.write('[]'); empty.flush()
    sys.argv = ['build.py', '--src', os.path.join(HERE, 'src', 'calculator.html'),
                '--district', os.path.join(HERE, 'data', 'boundary.geojson'),
                '--hydrants', os.path.join(HERE, 'data', 'hydrants.json'),
                '--town-hydrants', empty.name,
                '--out', os.path.join(HERE, 'dist', 'Relay Pumping Pre-plan - New Canaan.html')]
    runpy.run_path(os.path.join(HERE, '..', 'build.py'), run_name='__main__')
