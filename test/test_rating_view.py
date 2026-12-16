"""Rating summary and rating views on both backends, with synthetic images only."""
import json

import pytest
from PIL import Image

from local.rview import RViewAPI
from remote import server
from remote.server import RViewRemoteAPI
from rview_media import current_ratings, directory_argument, rating_summary


def make_folder(path, names):
    path.mkdir()
    for name in names:
        Image.new('RGB', (8, 6), 'teal').save(path / name)
    return path


def write_ratings(directory, rows, tail=''):
    with (directory / 'rview-ratings.jsonl').open('w', encoding='utf-8') as stream:
        for name, rating in rows:
            stream.write(json.dumps({'file': name, 'rating': rating, 'at': '2026-12-16T00:00:00+00:00'}) + '\n')
        stream.write(tail)


@pytest.fixture
def rated(tmp_path):
    directory = make_folder(tmp_path / 'set', [f'{i}.png' for i in range(8)])
    write_ratings(directory, [
        ('0.png', 2), ('1.png', 2), ('1.png', 1),   # last line wins: 1.png is +1
        ('2.png', -2), ('3.png', -1), ('4.png', 2), ('4.png', 0),  # 4.png returned to ordinary
        ('gone.png', 2), ('moved.png', -2),         # no longer in the folder
        ('5.png', 7), ('6.png', '2'),               # unknown values are ignored
    ], tail='{"file": "7.png", "rating": -2\n')     # an unfinished last line is ignored
    return directory


def test_latest_rating_wins_and_broken_lines_are_skipped(rated):
    ratings = current_ratings(rated)
    assert ratings == {'0.png': 2, '1.png': 1, '2.png': -2, '3.png': -1, '4.png': 0,
                       'gone.png': 2, 'moved.png': -2}
    assert current_ratings(rated.parent) == {}


def test_summary_counts_existing_images_and_groups_zero_with_unrated(rated):
    images = sorted(p for p in rated.iterdir() if p.suffix == '.png')
    summary = rating_summary(rated, images)
    # 4.png (0), 5.png, 6.png, 7.png (no valid rating) are ordinary; gone/moved are not counted.
    assert summary == {'has_ratings': True, 'total': 8,
                       'counts': {'2': 1, '1': 1, '0': 4, '-1': 1, '-2': 1}}
    assert sum(summary['counts'].values()) == summary['total']


@pytest.mark.parametrize('backend', [RViewAPI, RViewRemoteAPI])
def test_rating_view_is_fixed_until_chosen_again(rated, backend):
    api = backend(str(rated))
    assert api.get_rating_summary()['counts']['2'] == 1
    assert api.set_rating_view(0) == {'success': True, 'rating': 0, 'count': 4}
    assert api.get_image_count() == 4
    batch = api.get_images_batch(0, 30)
    assert [row['name'] for row in batch['images']] == ['4.png', '5.png', '6.png', '7.png']
    assert batch['total'] == batch['loaded'] == 4
    assert [row['name'] for row in api.get_images_batch(2, 30)['images']] == ['6.png', '7.png']
    # Rating while viewing does not reshuffle the fixed group; the summary sees it at once.
    assert api.rate_image(str(rated / '4.png'), 2)
    assert api.get_image_count() == 4
    assert api.get_rating_summary()['counts'] == {'2': 2, '1': 1, '0': 3, '-1': 1, '-2': 1}
    # Choosing again recounts.
    assert api.set_rating_view(2)['count'] == 2
    assert [row['name'] for row in api.get_images_batch(0, 30)['images']] == ['0.png', '4.png']
    # Moving or deleting removes an image from the view; new files do not join it.
    assert api.add_to_favorites(str(rated / '0.png'))
    Image.new('RGB', (8, 6)).save(rated / '8.png')
    assert api.get_image_count() == 1
    assert api.delete_image(str(rated / '4.png'))
    assert api.get_image_count() == 0
    assert api.set_rating_view(None)['count'] == 7   # 0 and 4 gone; 8.png is new
    assert api.get_image_count() == 7
    with pytest.raises(ValueError):
        api.set_rating_view(3)
    assert api.get_image_count() == 7


@pytest.mark.parametrize('backend', [RViewAPI, RViewRemoteAPI])
def test_folder_change_returns_to_all_and_ratings_file_opens_its_folder(rated, backend):
    other = make_folder(rated.parent / 'set2', ['a.png', 'b.png'])
    api = backend(str(rated))
    api.set_rating_view(-2)
    assert api.get_image_count() == 1
    assert api.get_rating_summary()['has_ratings']
    assert api.change_directory(str(other))
    assert api.get_image_count() == 2
    assert api.get_rating_summary() == {'has_ratings': False, 'total': 2,
                                        'counts': {'2': 0, '1': 0, '0': 2, '-1': 0, '-2': 0}}
    assert api.change_directory(str(rated / 'rview-ratings.jsonl'))
    assert api.get_current_directory() == str(rated)
    assert directory_argument(str(rated / 'rview-ratings.jsonl')) == rated
    assert directory_argument(str(other)) == other


def test_remote_rating_routes(rated, monkeypatch):
    monkeypatch.setattr(server, 'api', RViewRemoteAPI(str(rated)))
    client = server.app.test_client()
    assert client.get('/api/ratings/summary').json['counts']['-1'] == 1
    assert client.post('/api/view', json={'rating': -1}).json == {'success': True, 'rating': -1, 'count': 1}
    assert client.get('/api/count').json == {'count': 1}
    assert client.get('/api/image/0').data == (rated / '3.png').read_bytes()
    assert client.post('/api/view', json={'rating': 5}).status_code == 400
    assert client.post('/api/view', json={'rating': '1'}).status_code == 400
    assert client.get('/api/count').json == {'count': 1}
    assert client.post('/api/rating', json={'image_path': str(rated / '3.png'), 'rating': 0}).json == {'success': True}
    assert client.post('/api/view', json={'rating': None}).json['count'] == 8
