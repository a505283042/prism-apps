# P1.3.3.0b 应用仓库迁移验收记录（2026-12-04）

来源 `a505283042/aster-apps` 的 `f0f217f3428d086071fd0574446f7220f8e09d3b` 是 `a505283042/prism-apps` 主线 `051baa247b53cea0771e9e8979d8029b5dce13d6` 的祖先，Git 历史连续。两提交之间新增 4 个、修改 18 个已跟踪文件，没有删除文件；原有 APP ID、素材、AppStore、StoreServer、测试及第三方许可记录得以保留。`prism-apps` 主线还包含后续 S31 OpenTyrian 移植。

在干净的 `051baa2` 检出上，使用 Prism SDK 测得：

- `python3 -m unittest discover -s tests -v`：7/7 通过。
- `python3 -m unittest StoreServer.test_server -v`：12/12 通过。
- `ASTER_SDK=/mnt/d/ESP32/prism-sdk python3 -m unittest discover -s common/tests -p 'test_*.py' -v`：4/4 通过。测试入口已改用统一的 Prism SDK 路径解析；需要事先准备 SDL2 头文件。
- `ASTER_WORKSPACE=<prism-apps>/HiFiPlayer ASTER_SDK=<prism-sdk> ASTER_WASI_SDK=<prism-sdk>/toolchain/wasi-sdk-24.0-x86_64-linux ASTER_WAMRC=<prism-sdk>/toolchain/wamrc python3 <prism-sdk>/tools/build.py HiFiPlayer --target riscv --aot`：构建及 SDK 校验通过。包为 `aster.hifi` 0.5.0-alpha.10、ABI 4.5.0、`fakepod-s31`、RISC-V AOT Target 2、1,063,720 字节，SHA-256 `681a84326c3468ab73b02d0eb3ea8543e06d9b732484c03a575e5ea70281ad71`；35 个导入均可解析。

以上是历史、主机测试和包校验。该包尚未通过本次迁移组合的 S31 安装与运行验收；模拟器及跨仓库 CI 也留在 0c–0f。旧 Aster 发布源仅作历史引用，0e 完成独立发布配置之前不启用 Prism 发布。
