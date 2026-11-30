from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent

class BootDtb(unittest.TestCase):
    def test_runtime_memory_and_mac_preserved_without_changing_os_tree(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name, body in [('normal', '''/dts-v1/;
/ { #address-cells=<2>; #size-cells=<2>;
 memory@0 { device_type="memory"; reg=<0 0 0 0x40000000>; };
 aliases { ethernet0="/ethernet"; };
 ethernet { compatible="test-normal"; };
};'''), ('live', '''/dts-v1/;
/ { #address-cells=<2>; #size-cells=<2>;
 memory@0 { device_type="memory"; reg=<0 0 0 0x80000000 0 0x80000000 0 0x80000000>; };
 aliases { ethernet0="/ethernet"; };
 ethernet { local-mac-address=[02 11 22 33 44 55]; };
};''')]:
                (d/f'{name}.dts').write_text(body)
                subprocess.run(['dtc','-q','-I','dts','-O','dtb','-o',str(d/f'{name}.dtb'),str(d/f'{name}.dts')], check=True)
            r = subprocess.run(['sh',str(HERE/'hc4-prepare-dtb'),str(d/'normal.dtb'),str(d/'live.dtb'),str(d/'out.dtb')], capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            def get(node, prop, kind):
                return subprocess.check_output(['fdtget','-t',kind,str(d/'out.dtb'),node,prop]).decode().strip()
            self.assertEqual(get('/memory@0','reg','x'),'0 0 0 80000000 0 80000000 0 80000000')
            self.assertEqual(get('/ethernet','local-mac-address','bx'),'2 11 22 33 44 55')
            self.assertEqual(get('/ethernet','compatible','s'),'test-normal')

if __name__ == '__main__':
    unittest.main()
