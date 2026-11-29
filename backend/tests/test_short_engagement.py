"""Repeat-view planning must stay honest and source-grounded."""
import facebook_stories as stories
import short_engagement as engagement


def test_plan_front_loads_a_source_faithful_hook_and_grounded_question():
    title = "Kenapa warung ini tiba-tiba ramai?"
    body = (
        "Kenapa warung ini tiba-tiba ramai? Orang berhenti di depan etalase karena harga "
        "ditulis ulang. Setelah dibaca, ternyata ada catatan kecil soal porsi. Jadi ramai "
        "karena orang penasaran membaca catatan itu, bukan karena ada angka pasti."
    )
    result = engagement.plan(title, body, duration=24)
    assert result['version'] == 1
    assert result['hook'].startswith('Kenapa warung ini')
    assert result['hook_seconds'] == 2.0
    assert '?' in result['open_loop']
    assert result['payoff_echo'] is True
    assert result['discussion_prompt'].endswith('?')
    assert result['edit']['front_load_hook'] is True
    assert result['edit']['natural_loop_without_repeated_footage'] is True
    assert all(value is False for value in result['limits'].values())


def test_manufactured_hype_is_rejected_before_it_becomes_a_hook():
    result = engagement.plan('Pasti viral, ini dijamin rame!', 'Auto viewer datang semua.')
    assert result['rejection_reason']
    assert result['edit']['no_fake_urgency'] is True
    assert result['limits']['engagement_bait'] is False


def test_short_or_empty_title_is_rejected_without_inventing_a_story():
    assert engagement.rejection_reason('ramai') 
    assert not engagement.rejection_reason('Konteks topik ramai di wilayah ini')


def test_discussion_is_appended_before_hashtags_and_never_duplicated():
    caption = 'Cerita singkat tentang pilihan itu.\n\n#TopikRamai #Konteks'
    prompt = 'Menurutmu, bagian mana yang paling penasaran?'
    value = engagement.with_discussion(caption, prompt)
    assert value.index(prompt) < value.index('#TopikRamai')
    assert engagement.with_discussion(value, prompt) == value
    assert engagement.with_discussion(caption, '') == caption


def test_missing_data_stays_unknown_instead_of_claiming_a_payoff():
    result = engagement.plan('Topik hangat di pasar tradisional', '', duration=30)
    assert result['payoff_echo'] is False
    assert result['open_loop'] == result['hook']
    assert result['discussion_prompt']


def test_facebook_story_plans_carry_a_grounded_discussion_without_fake_claims():
    plan = stories.plan('engagement-seed', 'reel', 'pocong minta koin ke pak RT saat ronda malam')
    value = plan['engagement']
    assert value['hook_seconds'] == 2.0
    assert value['discussion_prompt'].endswith('?')
    assert value['rejection_reason'] == ''
    assert value['limits']['views_guaranteed'] is False
    assert value['discussion_prompt'] in plan['caption']
    stories.verify_plan(plan)
