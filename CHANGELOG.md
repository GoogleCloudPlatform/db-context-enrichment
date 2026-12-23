# Changelog

## [0.8.3](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.8.2...v0.8.3) (2026-12-23)


### Features

* **evaluate:** emit per-engine default execs_per_minute and sqlgen_runners ([#250](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/250)) ([84ce12d](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/84ce12df36ddcc2ae0e7adee36b1a6777453af94))
* **evaluate:** support table_ids scoping for Spanner, Cloud SQL, and AlloyDB ([#244](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/244)) ([14d5897](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/14d589724643649f9441fc2251d9c7b534617b8c))


### Bug Fixes

* **dataset:** guard generate_dataset against silent overwrites and add merge mode ([#245](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/245)) ([2c05aea](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/2c05aea65eb764f186364d4ad5f327ceb60ccb38))
* **skills:** align AlloyDB evaluate and init templates with tools.yaml schema and ADC ([#246](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/246)) ([d9d2796](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/d9d2796b75950f181ca53b8fa893e617a1448e57))
* **skills:** guard Toolbox source-name lengths against 64-char MCP limit ([#249](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/249)) ([7366ba3](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/7366ba3341c0e904ad9ee4a5c95af5384ebc4313))

## [0.8.2](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.8.1...v0.8.2) (2026-11-16)


### Features

* **skills:** add BigQuery database association support for Context Set uploads ([#237](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/237)) ([672afee](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/672afeebfc7bd7dcd9ae52084008dfed29bf30ad))


### Bug Fixes

* **ci:** use keyless Cloud Build metadata-server ADC instead of static SA key ([#232](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/232)) ([3beafbe](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/3beafbe1e55d71272c966486b60fde27ca2758e8))

## [0.8.1](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.8.0...v0.8.1) (2026-11-06)


### Bug Fixes

* **plugin:** resolve Antigravity release feedback for toolbox routing, context set uploads, and hillclimb validation ([#231](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/231)) ([a843b1c](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/a843b1c8a83620c3be82049c45ef501bba107cca))

## [0.8.0](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.7.5...v0.8.0) (2026-11-02)


### ⚠ BREAKING CHANGES

* autonomous hill-climbing with managed Context Set MCP tools and generalizability (holdout) testing ([#229](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/229))

### Features

* add BigQuery support to evaluation config generation ([#194](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/194)) ([ab96075](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/ab96075c8e11f3808132bf86ac6e0c2c6069bad1))
* autonomous hill-climbing with managed Context Set MCP tools and generalizability (holdout) testing ([#229](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/229)) ([304bd78](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/304bd783c7cb64b48f708e9a93f14bb89c070261))


### Bug Fixes

* harden Claude CI ctxset MCP auth & evals, MQL validation/splitting, and skill references ([#230](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/230)) ([dc14567](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/dc1456781f46087303fa0cd381a22564672c15d2))

## [0.7.5](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.7.4...v0.7.5) (2026-10-10)


### Bug Fixes

* **deps:** trigger 0.7.5 release for toolbox 1.14.0 and evalbench 1.18.0 ([#226](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/226)) ([25eab6b](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/25eab6b6484cf4616c3d33903a08b2d8ea4aa6ef))

## [0.7.4](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.7.3...v0.7.4) (2026-10-08)


### Features

* **bigtable:** add Cloud Bigtable (BTQL) dialect guides, generator, and hotels fixture ([#214](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/214)) ([12e0e68](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/12e0e686d13ed2db221c47f12c58ff7d501bc4fa))
* **evaluate:** pluggable custom database engine SPI support for tools.yaml ([#222](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/222)) ([8ed41ff](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/8ed41ff9db1cd95e6323913c3b439f65cbe533c0))
* **firestore:** support firestore mongodb dialect ([#177](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/177)) ([cefa7e5](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/cefa7e522187909f8f04cde93c0a11eacd381a10))

## [0.7.3](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.7.2...v0.7.3) (2026-09-10)


### Features

* add validate_context_set MCP tool ([#173](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/173)) ([2afc5d1](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/2afc5d163bc0fb1dcf4255ce81ab166a5f7b765e))
* **hillclimb:** use evalbench pipeline_debug_info in gap analysis ([#213](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/213)) ([b42231f](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/b42231f5e6810fbffb19349da8e4a8e985f9b25d))
* Improve spanner graph context engineering - help infer relevant graph entities to use, fix yaml ([#215](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/215)) ([dfc8598](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/dfc85981b03beb5d08b8ed3f1e1517938b9eef46))
* **plugin:** add Antigravity mcp_config.json and sync its version pin ([#212](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/212)) ([a7cd839](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/a7cd83977f702555a785c3a77ac7136e83a009ae))
* **spanner:** add Spanner PostgreSQL context engineering support ([#216](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/216)) ([f5e26e1](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/f5e26e19c169c72247104516c29de72ca891dd69))


### Bug Fixes

* update SQL templates to use DISTINCT for value searches in Spann… ([#208](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/208)) ([a19bd96](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/a19bd960315941f641d34609565fbe4d3081be4c))
* update SQL templates to use DISTINCT for value searches in Spanner, ([a19bd96](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/a19bd960315941f641d34609565fbe4d3081be4c))

## [0.7.2](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.7.1...v0.7.2) (2026-08-05)


### Features

* **spanner:** add Spanner Graph context engineering support, GQL guidelines, and E2E CUJ test ([#204](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/204)) ([9761284](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/9761284e8fb2e54aff61c9ab6ea5f9f90b389b7d))

## [0.7.1](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.7.0...v0.7.1) (2026-08-05)


### Features

* **evaluate:** Use REST transport to enable working for unreleased proto fields ([#192](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/192)) ([c243711](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/c243711bde96cb0232f91c8e3e0107d95827e467))
* **plugin:** support agent plugin spec ([#205](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/205)) ([27852b1](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/27852b189c8dc47e78c9f2dff9235002b6a20708))

## [0.7.0](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.6.0...v0.7.0) (2026-07-25)


### Features

* Enable sheperding of users through context engineering workflow  ([#168](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/168)) ([3231e59](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/3231e5966ac305268929eaa5517ea2ea22194c3f))
* golden dataset generation and expansion ([#187](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/187)) ([694cc3c](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/694cc3cc2def917a31ca0cf64e01b9c56d5b1d81))
* **mcp:** add upload_context_set and download_context_set tools ([#178](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/178)) ([b4f7b13](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/b4f7b131e1ebe96d12fe08d7ebd012f126b56486))


### Bug Fixes

* restore Best Practices heading in context-generation-guide ([#174](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/174)) ([5d111e7](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/5d111e77d64c32b0b0a74852470f8ecac6e20cb2))


### Miscellaneous Chores

* release 0.7.0 ([#198](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/198)) ([350ec43](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/350ec43c7006002fe1dc1274e6cbbfdc986de15f))

## [0.6.0](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.5.1...v0.6.0) (2026-06-16)


### ⚠ BREAKING CHANGES

* drop legacy /autoctx:* slash commands in favor of agent skills ([#142](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/142))

### refactor

* drop legacy /autoctx:* slash commands in favor of agent skills ([#142](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/142)) ([bb273e0](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/bb273e08ed772b4b5dc7d8e6007bdcae0957d77a))


### Features

* add Claude Code plugin support ([#136](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/136)) ([44ab514](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/44ab514c95a9a269f149141e005f34d019dcb5fe))
* migrate MCP prompts and tools into Agent Skills ([#129](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/129)) ([bd8ff60](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/bd8ff603561f1dfd21c800b327eb07085ed088cf))
* support agy ([#143](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/143)) ([64b2b63](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/64b2b63cb881543df6f7867df3d403a4a5d47cad))


### Bug Fixes

* **autoctx-init:** correct Claude Code MCP reload instruction ([#158](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/158)) ([0fc6c31](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/0fc6c3118708fe54cffaff67b57d4f31a1c9dfba))
* dev setup for agy ([#146](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/146)) ([9f62481](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/9f62481dd3ea6a4c0ad219c4586afc07c91a6eb0))
* ensure critical information are available to Claude Code ([#145](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/145)) ([4017b02](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/4017b02acf5cd3ae1f91203a068685ad498a3e1a))
* gemini eval key ([#123](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/123)) ([1a24f6a](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/1a24f6a351aa7d6b6bf0af38501df1409edc980e))

## [0.5.1](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.5.0...v0.5.1) (2026-05-15)


### Features

* **config:** bump default model to gemini-3.1-flash-lite ([#122](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/122)) ([e0b4579](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/e0b4579678e37b1fc4a4d7e21119d46a6d4d1598))


### Bug Fixes

* modernize package discovery and refine error handling ([#104](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/104)) ([81b217e](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/81b217e497096af6cedfdfa1535ff982cf57fa7b))
* modernize setuptools configuration and add missing init files ([410627b](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/410627b43dad15da30d66f63c27569971ff6d295))
* repo variable in cloud build ([#115](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/115)) ([ba3f550](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/ba3f55064b740a55543e7ac48e617fee82bd01c9))
* separate error messages for missing vs unreadable config files ([09bf799](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/09bf799e29eb382c8e12415c4bf1ab6ada4218a2))

## [0.5.0](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.4.3...v0.5.0) (2026-04-21)


### Features

* **autoctx:** introduce automated context generation ([#95](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/95)) ([57f8aa7](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/57f8aa7b4f0d957cbbcd46b5bdd3f5cc8e8a4a82))
* **bootstrap:** enrich workflow with user-provided docs and code ([#70](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/70)) ([04c8455](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/04c8455ead11cd9abfa93a01bc7fab3b4dbbb157))
* **bootstrap:** enrich workflow with user-provided docs and code ([#72](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/72)) ([bd04743](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/bd047438adbe21157f53c0ed613ae8e63d5f3ca3))
* **evaluate:** add custom runner configs to lower evalbench parallelism ([#65](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/65)) ([f0758fa](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/f0758fae4e8fc529f726537551f102894d038d7c))
* **evaluate:** populate gcp_project_id in llmrater config ([#90](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/90)) ([016af70](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/016af70725ebbea413dfb114513837ab63bdbeb2))
* **evaluate:** simplify golden dataset format and write configs dire… ([#68](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/68)) ([a76b4bb](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/a76b4bbf16e8ea646af87bba28361e6b4a4686f8))
* **evaluate:** support llm rater configuration in evalbench generator ([#64](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/64)) ([d181b82](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/d181b82f4582c0d906600581e424cdc0bf4a3d86))
* **evaluate:** unify failure reporting and add execution errors ([#80](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/80)) ([c11ff47](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/c11ff4787f6229c70f9b5eb4dd8599da75fd0819))
* **evaluate:** use gemini-2.5-pro for evaluation rater ([#67](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/67)) ([5c8f92d](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/5c8f92d5c41c4c322fc2af71b41f753576837f84))
* **facet:** enforce qualified table names in prompts ([#85](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/85)) ([b37480f](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/b37480f2a6db32d76f10f04ade46f24a2e55908c))
* **hillclimb:** support eval result reading tool ([#69](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/69)) ([bb5a249](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/bb5a249afc075eb98826c9ae25711d3a258124aa))
* **mcp:** add autoctx-hillclimb workflow skill and tools ([#59](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/59)) ([2236964](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/2236964f90198d7ea8ad047449e9c8769405dca1))
* **mcp:** adopt ADC support for Cloud SQL and AlloyDB ([#78](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/78)) ([f4091fa](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/f4091fa15df50aa055d9efce766cfeacda22ce9b))
* **mcp:** centralize Gemini model configuration ([#73](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/73)) ([97c5c25](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/97c5c253d71a2a5818eaf466f9d5f196fdc3ba39))
* **mcp:** migrate autoctx infrastructure to autoctx/ folder ([#92](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/92)) ([0b4f52d](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/0b4f52df743ccfce6037bcb783932f499bb69554))
* **mcp:** switch default model to gemini-2.5-flash ([#93](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/93)) ([60800e5](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/60800e55ee30f5fa4773de1ace76dd238ea4ca46))
* **mcp:** update evalbench version to 1.4.0 ([#83](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/83)) ([0b4ffb3](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/0b4ffb322e644b6d38c33ccecf4cef8f2582cfb4))
* **skills:** update bootstrap skill to include upload URL ([#77](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/77)) ([fd65bff](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/fd65bff761ac65056e4f5a8d3161ec003e0f9378))


### Miscellaneous Chores

* force release version 0.5.0 ([da04e7c](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/da04e7c990d6ef7b94a56779d6f1b312bcc3f59d))
* force release version 0.5.0 ([#97](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/97)) ([82364d6](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/82364d613c2b27d0b105302de8503afeac60a842))

## [0.4.3](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.4.2...v0.4.3) (2026-04-02)


### Features

* add Spanner and CloudSQL support to value search generation ([#50](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/50)) ([5a56582](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/5a565825292bc0c8ecab82b30a9dbc9f021d6a63))
* **value-search:** extend support to Spanner, MySQL, and Postgres ([5a56582](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/5a565825292bc0c8ecab82b30a9dbc9f021d6a63))


### Bug Fixes

* **build:** disable strip and upx to resolve windows pyinstaller crash ([#52](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/52)) ([e07c52b](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/e07c52bd353c0b1f7c9fe15c4ffd2da1c2dc3a5f))

## [0.4.2](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.4.1...v0.4.2) (2026-03-25)


### Bug Fixes

* **build:** bundle lupa and fakeredis in PyInstaller executable ([#45](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/45)) ([b4202d0](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/b4202d076066bbb2cce4c8972c6c2d8447a13ef2))

## [0.4.1](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.4.0...v0.4.1) (2026-03-25)


### Features

* add value index generation functionality ([#42](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/42)) ([e3784ae](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/e3784ae3bbe4da8c24c4735568b6bc983f3b120d))

## [0.4.0](https://github.com/GoogleCloudPlatform/db-context-enrichment/compare/v0.3.0...v0.4.0) (2026-03-06)


### Features

* bundle genai-toolbox binary to streamline extension installation ([#27](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/27)) ([5090d68](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/5090d68e3937b3e2d303626145c2d205162f735d))
* **skill:** skill for authoring tools.yaml ([#28](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/28)) ([f69ca39](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/f69ca397d7d6649a363576da4214fc12e80bb8b6))


### Bug Fixes

* **ci:** add required github app config to trigger release please ([#35](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/35)) ([f641fbd](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/f641fbd2c9862fd5f77032571bce1a50efa96654))
* **ci:** remove component from release please config to use root tag ([#30](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/30)) ([9cc7205](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/9cc7205652b52552dd3ee25f34c2a6dfdc23124e))
* **ci:** remove unsupported toml config from release please ([#33](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/33)) ([edc30a5](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/edc30a57f7bfbcba4ee2beaeeb1035cdb3d75035))
* **ci:** strictly align release-please config with mcp-toolbox and add debug workflow ([#34](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/34)) ([27bbbf0](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/27bbbf08767e37d18c8a27c776dded600e3bdd64))


### Miscellaneous Chores

* force 0.4.0 release via footer ([#32](https://github.com/GoogleCloudPlatform/db-context-enrichment/issues/32)) ([c133b9b](https://github.com/GoogleCloudPlatform/db-context-enrichment/commit/c133b9b7347c23a74126054f73b2895714948c85))
