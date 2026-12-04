# -*- coding: utf-8 -*-
"""
ZHC 安全工厂 · 回归测试（纯标准库 unittest，无网络、无副作用到正式目录）

运行：
    python 验证\\安全\\测试_安全工厂.py -v

沙盒策略：所有篡改类用例在 temp 沙盒副本上执行，绝不改动 D:\\DevEnv\\zhc 正式文件。
"""

import os
import sys
import json
import shutil
import tempfile
import unittest
import datetime

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
安全路径 = os.path.join(根, "安全")
sys.path.insert(0, 安全路径)

import 签名 as 签名模块      # noqa: E402
import 完整性 as 完整性模块  # noqa: E402
import 水印 as 水印模块      # noqa: E402
import 授权 as 授权模块      # noqa: E402


class 测试_签名(unittest.TestCase):
    def test_rfc8032自检(self):
        好, 说 = 签名模块.Mxh_算法自检()
        self.assertTrue(好, 说)

    def test_签名往返与篡改拒绝(self):
        私, 公 = 签名模块.Mxh_生成密钥对()
        数据 = "老孟中文编程".encode("utf-8")
        签 = 签名模块.Mxh_签名(私, 数据)
        self.assertTrue(签名模块.Mxh_验签(公, 数据, 签))
        self.assertFalse(签名模块.Mxh_验签(公, 数据 + b"x", 签))

    def test_错误公钥不通过(self):
        公1 = 签名模块.Mxh_生成密钥对()[1]
        私2, 公2 = 签名模块.Mxh_生成密钥对()
        签 = 签名模块.Mxh_签名(私2, b"data")
        self.assertTrue(签名模块.Mxh_验签(公2, b"data", 签))
        self.assertFalse(签名模块.Mxh_验签(公1, b"data", 签))

    def test_非法输入抛统一异常(self):
        with self.assertRaises(签名模块.Mxh_安全_签名错误):
            签名模块.Mxh_签名("zz", b"x")
        with self.assertRaises(签名模块.Mxh_安全_签名错误):
            签名模块.Mxh_验签("00" * 32, b"x", b"short")


class 测试_完整性(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.沙盒 = tempfile.mkdtemp(prefix="zhc_safe_")
        # 只复制清单/签名/公钥与核心文件，不复制私钥
        for 名 in ("指纹清单.json", "指纹清单.sig", "公钥.txt"):
            源 = os.path.join(安全路径, 名)
            if os.path.isfile(源):
                shutil.copy2(源, os.path.join(cls.沙盒, 名))
        清单 = json.load(open(os.path.join(安全路径, "指纹清单.json"), encoding="utf-8"))
        for 项 in 清单["文件"]:
            相对 = 项["路径"].replace("/", os.sep)
            源 = os.path.join(根, 相对)
            目 = os.path.join(cls.沙盒, 相对)
            os.makedirs(os.path.dirname(目), exist_ok=True)
            shutil.copy2(源, 目)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.沙盒, ignore_errors=True)

    def _校验(self):
        return 完整性模块.Mxh_校验(根=self.沙盒, 做环境探测=False, 清单目录=self.沙盒)

    def _重制(self):
        """把沙盒恢复成与正式目录一致。"""
        清单 = json.load(open(os.path.join(安全路径, "指纹清单.json"), encoding="utf-8"))
        for 项 in 清单["文件"]:
            相对 = 项["路径"].replace("/", os.sep)
            shutil.copy2(os.path.join(根, 相对), os.path.join(self.沙盒, 相对))

    def test_全绿为通过档(self):
        报告 = self._校验()
        self.assertEqual(报告["档位"], 完整性模块.档_通过, 报告["原因"])

    def test_内核被改为拒跑(self):
        p = os.path.join(self.沙盒, "zhc.py")
        with open(p, "ab") as f:
            f.write(b"\n# tampered\n")
        try:
            报告 = self._校验()
            self.assertEqual(报告["档位"], 完整性模块.档_拒跑)
            self.assertTrue(any("核心资产变动" in r for r in 报告["原因"]))
        finally:
            self._重制()

    def test_桥被改为拒跑(self):
        """桥是独立入口，改动必须直接停跑，不能只降级（否则改桥删掉自检仍提供服务）。"""
        p = os.path.join(self.沙盒, "桥", "zhc_bridge.py")
        with open(p, "ab") as f:
            f.write(b"\n# tampered\n")
        try:
            self.assertEqual(self._校验()["档位"], 完整性模块.档_拒跑)
        finally:
            self._重制()

    def test_删除核心文件被检出(self):
        p = os.path.join(self.沙盒, "知识库", "知识库.py")
        备份 = p + ".bak"
        shutil.move(p, 备份)
        try:
            报告 = self._校验()
            self.assertGreaterEqual(报告["档位"], 完整性模块.档_降级)
            self.assertEqual(报告["明细"].get("知识库/知识库.py"), "缺失")
        finally:
            shutil.move(备份, p)

    def test_伪造清单被拒(self):
        p = os.path.join(self.沙盒, "指纹清单.json")
        原文 = open(p, encoding="utf-8").read()
        改 = json.loads(原文)
        改["文件"][0]["摘要"] = "0" * 64
        with open(p, "w", encoding="utf-8") as f:
            json.dump(改, f, ensure_ascii=False)
        try:
            self.assertEqual(self._校验()["档位"], 完整性模块.档_拒跑)
        finally:
            with open(p, "w", encoding="utf-8") as f:
                f.write(原文)

    def test_反调试探测(self):
        def 探针(*a, **k):
            return None
        sys.settrace(探针)
        try:
            可疑, 高危 = 完整性模块.Mxh_环境探测()
            self.assertTrue(高危)
            self.assertTrue(any("跟踪钩子" in x for x in 可疑))
        finally:
            sys.settrace(None)

    def test_启动自检不抛异常(self):
        self.assertIn(完整性模块.Mxh_启动自检(严格=False), (0, 3))


class 测试_水印(unittest.TestCase):
    def test_载荷生成与校验(self):
        载 = 水印模块.Mxh_生成载荷("公众号", "客户甲", 7)
        self.assertEqual(len(载), 24)
        self.assertTrue(水印模块.Mxh_校验载荷(载, "公众号", "客户甲", 7))
        self.assertFalse(水印模块.Mxh_校验载荷(载, "公众号", "客户甲", 8))
        self.assertFalse(水印模块.Mxh_校验载荷(载, "别的渠道", "客户甲", 7))

    def test_嵌入与提取(self):
        载 = 水印模块.Mxh_生成载荷("渠道A", "客户B", 3)
        文 = 水印模块.Mxh_嵌入文本("# 标题\n正文\n", 载)
        self.assertEqual(len(水印模块.Mxh_提取文本(文)), 1)
        self.assertEqual(水印模块.Mxh_提取文本(文)[0], 载)
        # 水印为不可见字符，去掉后正文应还原
        去 = "".join(ch for ch in 文 if ch not in ("\u200b", "\u200c", "\u200d"))
        self.assertEqual(去.strip(), "# 标题\n正文".strip())

    def test_篡改载荷被拒(self):
        载 = bytearray(水印模块.Mxh_生成载荷("渠道A", "客户B", 1))
        载[5] ^= 0xFF
        self.assertFalse(水印模块.Mxh_校验载荷(bytes(载)))

    def test_嵌入文件不改可见内容(self):
        目录 = tempfile.mkdtemp(prefix="zhc_wm_")
        try:
            p = os.path.join(目录, "示例.py")
            原文 = "# 注释\nprint(1)\n"
            with open(p, "w", encoding="utf-8") as f:
                f.write(原文)
            载 = 水印模块.Mxh_生成载荷("渠道", "客户", 1)
            r = 水印模块.Mxh_嵌入文件(p, 载, 备份=False)
            self.assertEqual(r["动作"], "已嵌入")
            后 = open(p, encoding="utf-8").read()
            self.assertTrue(后.startswith(原文))
            self.assertEqual(len(水印模块.Mxh_提取文本(后)), 1)
            # 二次嵌入应跳过，不重复叠水印
            self.assertEqual(水印模块.Mxh_嵌入文件(p, 载, 备份=False)["动作"], "跳过")
        finally:
            shutil.rmtree(目录, ignore_errors=True)


class 测试_授权(unittest.TestCase):
    def setUp(self):
        self.私, self.公 = 签名模块.Mxh_生成密钥对()
        self.码 = 授权模块.Mxh_机器码()

    def test_机器码格式与稳定(self):
        码 = 授权模块.Mxh_机器码()
        self.assertRegex(码, r"^[0-9A-F]{4}(-[0-9A-F]{4}){5}$")
        self.assertEqual(码, 授权模块.Mxh_机器码())

    def test_正常授权通过(self):
        授 = 授权模块.Mxh_签发授权(self.私, self.码, 客户="客户甲", 版本上限="1.0.15")
        好, 因 = 授权模块.Mxh_校验授权(授, 公钥hex=self.公, 需要功能=["内核", "桥"])
        self.assertTrue(好, 因)

    def test_异机授权被拒(self):
        授 = 授权模块.Mxh_签发授权(self.私, "AAAA-BBBB-CCCC-DDDD-EEEE-FFFF")
        好, 因 = 授权模块.Mxh_校验授权(授, 公钥hex=self.公)
        self.assertFalse(好)
        self.assertTrue(any("机器不匹配" in x for x in 因))

    def test_过期授权被拒(self):
        今 = datetime.date(2026, 11, 25)
        授 = 授权模块.Mxh_签发授权(self.私, self.码, 签发日=datetime.date(2025, 1, 1),
                                  到期日=datetime.date(2025, 12, 31))
        好, 因 = 授权模块.Mxh_校验授权(授, 公钥hex=self.公, 今天=今)
        self.assertFalse(好)
        self.assertTrue(any("到期" in x for x in 因))

    def test_改授权内容被拒(self):
        授 = 授权模块.Mxh_签发授权(self.私, self.码, 客户="客户甲")
        改 = dict(授, 客户="客户乙")
        好, 因 = 授权模块.Mxh_校验授权(改, 公钥hex=self.公)
        self.assertFalse(好)
        self.assertTrue(any("签名无效" in x for x in 因))

    def test_功能位缺失被拒(self):
        授 = 授权模块.Mxh_签发授权(self.私, self.码, 功能=["内核"])
        好, 因 = 授权模块.Mxh_校验授权(授, 公钥hex=self.公, 需要功能=["智能"])
        self.assertFalse(好)
        self.assertTrue(any("未包含功能" in x for x in 因))


if __name__ == "__main__":
    unittest.main(verbosity=2)
