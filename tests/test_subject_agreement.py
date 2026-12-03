import subprocess
from pathlib import Path

from primer.curriculum import Curriculum
from primer.learning_games.catalog import for_curriculum


def test_grammar_game_links_the_exercise_to_its_lesson():
    curriculum = Curriculum()
    node = curriculum.nodes['lang.2.grammar']
    links = for_curriculum(curriculum).existing_activities(node)
    assert any(link['kind'] == 'activity' and link['href'] == '/app/language/subject-agreement/index.html'
               for link in links)


def test_agreement_contrasts_and_game_marking():
    root = Path(__file__).resolve().parents[1]
    subprocess.run(['node', '--test', 'tests/subject-agreement.test.mjs'], cwd=root, check=True)
