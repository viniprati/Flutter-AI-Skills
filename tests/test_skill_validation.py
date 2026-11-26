"""Behavioral checks for the catalog validator's failure paths."""

from __future__ import annotations

import tempfile
import unittest
from contextlib import chdir
from pathlib import Path

from scripts.validate_skills import (
    EXPECTED_SKILLS,
    REQUIRED_FILES,
    validate_local_links,
    validate_repository,
)


class CatalogValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for relative in REQUIRED_FILES:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("Arquivo de teste.\n", encoding="utf-8")
        for name in EXPECTED_SKILLS:
            directory = self.root / "skills" / name
            directory.mkdir(parents=True)
            (directory / "SKILL.md").write_text(
                f"---\nname: {name}\n"
                f"description: Executa {name} quando solicitado em um projeto Flutter.\n"
                "---\n\n# Procedimento\n\nInspecione o projeto e valide a alteração.\n",
                encoding="utf-8",
            )

    def skill_file(self, name: str = "flutter-project-setup") -> Path:
        return self.root / "skills" / name / "SKILL.md"

    def test_valid_catalog(self) -> None:
        self.assertEqual(validate_repository(self.root), [])

    def test_missing_skill_and_empty_required_file(self) -> None:
        self.skill_file().unlink()
        (self.root / "LICENSE").write_text("", encoding="utf-8")
        errors = "\n".join(validate_repository(self.root))
        self.assertIn("SKILL.md: arquivo obrigatório ausente", errors)
        self.assertIn("LICENSE: arquivo obrigatório vazio", errors)

    def test_duplicate_yaml_key_is_rejected(self) -> None:
        path = self.skill_file()
        path.write_text(
            "---\nname: flutter-project-setup\nname: another-name\n"
            "description: Uma descrição.\n---\n\nCorpo.\n",
            encoding="utf-8",
        )
        self.assertIn("chave YAML duplicada", "\n".join(validate_repository(self.root)))

    def test_name_and_description_constraints(self) -> None:
        path = self.skill_file()
        path.write_text(
            "---\nname: Flutter--Setup\ndescription: ''\n---\n\nCorpo.\n",
            encoding="utf-8",
        )
        errors = "\n".join(validate_repository(self.root))
        self.assertIn("name deve ter 1–64 caracteres", errors)
        self.assertIn("description deve ter 1–1024 caracteres", errors)

    def test_broken_relative_link_but_not_external_or_fragment(self) -> None:
        path = self.skill_file()
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\n[guia](references/missing.md) [site](https://example.org) [seção](#secao)\n")
        errors = "\n".join(validate_repository(self.root))
        self.assertIn("referência local inexistente: references/missing.md", errors)
        self.assertNotIn("https://example.org", errors)

    def test_links_still_resolve_after_copying_one_skill(self) -> None:
        skill = self.skill_file()
        guide = skill.parent / "references" / "guia.md"
        guide.parent.mkdir()
        guide.write_text("[Entrada](../SKILL.md)", encoding="utf-8")
        with skill.open("a", encoding="utf-8") as stream:
            stream.write("\n[Guia](references/guia.md)\n")
        (self.root / "docs" / "getting-started.md").write_text(
            "[Catálogo](../README.md)", encoding="utf-8"
        )
        self.assertEqual(validate_repository(self.root), [])

        with guide.open("a", encoding="utf-8") as stream:
            stream.write("\n[Outro guia](../../flutter-testing/SKILL.md)\n")
        self.assertIn(
            f"{guide}: referência fora da pasta da skill: ../../flutter-testing/SKILL.md",
            validate_repository(self.root),
        )

    def test_generated_directories_do_not_supply_catalog_documents(self) -> None:
        for relative in (
            ".venv/Lib/site-packages/pip", "skills/build", "skills/flutter-testing/.dart_tool",
        ):
            generated = self.root / relative
            generated.mkdir(parents=True)
            (generated / "README.md").write_text("[Guia](missing.md)", encoding="utf-8")
            (generated / "cache").touch()
        self.assertEqual(validate_repository(self.root), [])

    def test_skill_rejects_machine_paths_on_any_host(self) -> None:
        skill = self.skill_file()
        targets = (
            skill.as_posix(), skill.as_uri(), "/tmp/manual.md", "D:/docs/manual.md",
            r"\\pc\docs\manual.md",
        )
        with skill.open("a", encoding="utf-8") as stream:
            for target in targets:
                stream.write(f"\n[Manual](<{target}>)\n")
            stream.write("\n[Site](https://example.org/a) [Imagem](//example.org/b)\n")
        errors = validate_repository(self.root)
        prefix = f"{skill}: referência local deve ser relativa à pasta da skill"
        self.assertCountEqual(errors, [f"{prefix}: {target}" for target in targets])

    def test_relative_repository_and_document_arguments(self) -> None:
        skill = self.skill_file()
        with skill.open("a", encoding="utf-8") as stream:
            stream.write("\n[Entrada](SKILL.md)\n")
        with chdir(self.root):
            self.assertEqual(validate_local_links(skill.relative_to(self.root), Path(".")), [])

    def test_indented_delimiter_belongs_to_multiline_yaml_value(self) -> None:
        self.skill_file().write_text(
            "---\nname: flutter-project-setup\ndescription: |-\n"
            "  ---\n  Use para preparar o projeto.\n---\n\nCorpo.\n",
            encoding="utf-8",
        )
        self.assertEqual(validate_repository(self.root), [])

    def test_yaml_string_limits_apply_to_the_entire_value(self) -> None:
        for optional in ("compatibility: null", f"compatibility: '{'x' * 500} '"):
            with self.subTest(optional=optional):
                self.skill_file().write_text(
                    f"---\nname: flutter-project-setup\ndescription: ' {'x' * 1024}'\n"
                    f"{optional}\n---\n\nCorpo.\n",
                    encoding="utf-8",
                )
                errors = "\n".join(validate_repository(self.root))
                self.assertIn("compatibility deve ter 1–500 caracteres", errors)
                self.assertIn("description deve ter 1–1024 caracteres", errors)

    def test_placeholder_outside_code_block_only(self) -> None:
        path = self.skill_file()
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\n```text\nTODO: dado de demonstração\n```\n")
        self.assertEqual(validate_repository(self.root), [])
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\nTODO: escrever instruções\n")
        self.assertIn("marcador de conteúdo incompleto", "\n".join(validate_repository(self.root)))

    def test_empty_supporting_resource(self) -> None:
        resource = self.skill_file().parent / "references" / "details.md"
        resource.parent.mkdir()
        resource.write_text("", encoding="utf-8")
        self.assertIn("arquivo auxiliar vazio", "\n".join(validate_repository(self.root)))

    def test_optional_frontmatter_types_and_unknown_field(self) -> None:
        self.skill_file().write_text(
            "---\nname: flutter-project-setup\n"
            "description: Prepara um projeto quando Flutter precisa ser configurado.\n"
            "compatibility: 123\nmetadata:\n  edition: 2\nextra: value\n"
            "---\n\nCorpo.\n",
            encoding="utf-8",
        )
        errors = "\n".join(validate_repository(self.root))
        self.assertIn("campos de frontmatter não previstos", errors)
        self.assertIn("compatibility deve ter 1–500 caracteres", errors)
        self.assertIn("metadata deve mapear texto para texto", errors)

    def test_unlisted_skill_directory(self) -> None:
        extra = self.root / "skills" / "flutter-extra"
        extra.mkdir()
        (extra / "SKILL.md").write_text(
            "---\nname: flutter-extra\ndescription: Use para teste.\n---\n\nTexto.\n",
            encoding="utf-8",
        )
        self.assertIn("diretório de skill não catalogado", "\n".join(validate_repository(self.root)))

    def test_case_insensitive_duplicate_directories(self) -> None:
        upper = self.root / "skills" / "Flutter-project-setup"
        try:
            upper.mkdir()
        except FileExistsError:
            self.skipTest("filesystem não distingue capitalização em nomes de diretório")
        (upper / "SKILL.md").write_text(
            "---\nname: Flutter-project-setup\ndescription: Use para teste.\n---\n\nTexto.\n",
            encoding="utf-8",
        )
        self.assertIn("diretório duplicado", "\n".join(validate_repository(self.root)))


if __name__ == "__main__":
    unittest.main()
