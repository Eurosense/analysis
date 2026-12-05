#!/usr/bin/env python3
import math
import os
import re
from collections import Counter
from datetime import datetime
from html import escape

import pandas as pd

stories = "../GitClone-stories"
file_path = stories + "/2026.12.03/CSVExport_d1c06283-3a51-4050-ac6d-ea29ae75f32cTRANSLATED.csv"
#file_path = "/mnt/chromeos/shared/GoogleDrive/SharedDrives/PROGETTI VARI/R extraction of stories/Protein transition/FoodRelatedStories.csv"
output_dir = "storyboard_output"

df = pd.read_csv(file_path)

# Selection of categories, countries, and IDs can be done by modifying the following lists.
# If left empty, all categories, countries, and IDs will be included in the storyboard.
selected_categories = ["Housing and Living Conditions"]
selected_ids = ["eugr_housing","EG_housing","ECI_housing","EGF_housing"]
category_id_operator = 'OR'  # Use 'OR' to match either selected categories or IDs
selected_ages = []  # Match one or more values from the 6.6 age question.
selected_countries = []
selected_3_1_corners = []


category_prefix = '1.2 What you described relates mainly to...(pick up to three)_'
age_column = '6.6 I am ...'
country_prefix = '6.4 My experience is from..._'
corner_3_1_prefix = '3.1 The experience you shared relates to..._'
corner_3_1_columns = {
    corner: f'{corner_3_1_prefix}{corner}'
    for corner in ('The past', 'The future', 'The present')
}

if category_id_operator not in ('AND', 'OR'):
    raise ValueError("category_id_operator must be either 'AND' or 'OR'")
if selected_ages:
    if age_column not in df.columns:
        raise ValueError(f'The selected age filter requires a {age_column!r} column')
    available_ages = set(df[age_column].dropna().astype(str))
    invalid_ages = [age for age in selected_ages if age not in available_ages]
    if invalid_ages:
        raise ValueError(f'Unknown age ranges: {invalid_ages}')

category_columns = [f'{category_prefix}{category}' for category in selected_categories if f'{category_prefix}{category}' in df.columns]
if selected_categories and not category_columns:
    raise ValueError(f'No selected categories found: {selected_categories}')
if selected_ids and 'meta_ID' not in df.columns:
    raise ValueError('The selected identifier filter requires a meta_ID column')
if selected_categories or selected_ids:
    selection_masks = []
    if selected_categories:
        selection_masks.append(df[category_columns].eq(1).any(axis=1))
    if selected_ids:
        selection_masks.append(df['meta_ID'].isin(selected_ids))
    selected_rows = selection_masks[0]
    for selection_mask in selection_masks[1:]:
        selected_rows = (
            selected_rows & selection_mask
            if category_id_operator == 'AND'
            else selected_rows | selection_mask
        )
    df = df.loc[selected_rows].copy()
if selected_ages:
    df = df.loc[df[age_column].isin(selected_ages)].copy()
if selected_3_1_corners:
    invalid_corners = [corner for corner in selected_3_1_corners if corner not in corner_3_1_columns]
    if invalid_corners:
        raise ValueError(f'Unknown 3.1 corners: {invalid_corners}')
    missing_columns = [column for column in corner_3_1_columns.values() if column not in df.columns]
    if missing_columns:
        raise ValueError(f'Missing 3.1 corner columns: {missing_columns}')
    corner_scores = df[list(corner_3_1_columns.values())].apply(pd.to_numeric, errors='coerce')
    highest_score = corner_scores.max(axis=1)
    selected_rows = pd.concat(
        [corner_scores[column].eq(highest_score) for corner, column in corner_3_1_columns.items() if corner in selected_3_1_corners],
        axis=1,
    ).any(axis=1)
    df = df.loc[selected_rows].copy()
country_columns = [f'{country_prefix}{country}' for country in selected_countries if f'{country_prefix}{country}' in df.columns]
if selected_countries and country_columns:
    df = df.loc[df[country_columns].eq(1).any(axis=1)].copy()
elif selected_countries:
    raise ValueError(f'No selected countries found: {selected_countries}')

SENTIMENT_COLUMN = '1.3 In general this experience was...'
SENTIMENT_COLORS = {'positive': '#2ca02c', 'negative': '#d62728', 'neutral': '#7f7f7f'}
AGE_COLORS = {
    'Under 16 years old': '#7c3aed',
    '16 - 24': '#2563eb',
    '25 - 34': '#0891b2',
    '35 - 54': '#16a34a',
    '55 - 65': '#ca8a04',
    'over 65': '#ea580c',
    'Unknown': '#6b7280',
}


def sentiment_group(value):
    value = str(value).strip().lower()
    if 'positive' in value:
        return 'positive'
    if 'negative' in value:
        return 'negative'
    return 'neutral'


def save_histogram(values, sentiments, title, output_path, labels, left_label=None, right_label=None,
                   as_percentage=False, show_counts=False, count_values=None, overlay_counts=False):
    data = pd.DataFrame({'value': values, 'sentiment': sentiments}).dropna(subset=['value'])
    if data.empty or not labels:
        return False
    width, height = 1000, 760
    left, right, axis_y, top = 90, 910, 560, 180
    bar_width = (right - left) / len(labels)
    counts = [{group: 0 for group in SENTIMENT_COLORS} for _ in labels]
    for _, row in data.iterrows():
        index = min(int(float(row['value']) * len(labels)), len(labels) - 1)
        counts[index][sentiment_group(row['sentiment'])] += 1
    max_count = max(sum(item.values()) for item in counts) or 1
    if as_percentage:
        tick_svg = ''.join(f'<text x="{left - 14}" y="{axis_y - (axis_y - top) * tick / 100 + 5:.2f}" text-anchor="end">{tick}%</text>' for tick in range(0, 101, 20))
    else:
        step = max(1, math.ceil(max_count / 5))
        tick_svg = ''.join(f'<text x="{left - 14}" y="{axis_y - (axis_y - top) * tick / max_count + 5:.2f}" text-anchor="end">{tick}</text>' for tick in range(0, max_count + 1, step))
    bars, count_labels = [], []
    for index, count in enumerate(counts):
        x = left + index * bar_width + 2
        y = axis_y
        total = sum(count.values())
        for group, color in SENTIMENT_COLORS.items():
            amount = 100 * count[group] / total if as_percentage and total else count[group]
            scale = 100 if as_percentage else max_count
            bar_height = (axis_y - top) * amount / scale
            y -= bar_height
            bars.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_width - 4:.2f}" height="{bar_height:.2f}" fill="{color}" />')
        if show_counts and count_values is not None:
            count_labels.append(f'<text x="{left + (index + .5) * bar_width:.2f}" y="{top - 8}" text-anchor="middle" font-size="12">{count_values[index]}</text>')
    overlay, right_axis = '', ''
    if overlay_counts:
        line_values = [sum(item.values()) for item in counts]
        line_max = max(line_values) or 1
        coords = []
        for index, value in enumerate(line_values):
            x1 = left + index * bar_width + 2
            x2 = x1 + bar_width - 4
            y = axis_y - (axis_y - top) * value / line_max
            if index:
                coords.extend([(x1, coords[-1][1]), (x1, y)])
            else:
                coords.append((x1, y))
            coords.append((x2, y))
        points = ' '.join(f'{x:.2f},{y:.2f}' for x, y in coords)
        overlay = f'<polyline points="{points}" fill="none" stroke="#111827" stroke-width="6" />'
        step = max(1, math.ceil(line_max / 5))
        ticks = list(range(0, line_max + 1, step))
        if ticks[-1] != line_max:
            ticks.append(line_max)
        right_axis = ''.join(f'<text x="{right + 14}" y="{axis_y - (axis_y - top) * tick / line_max + 5:.2f}" fill="#111827">{tick}</text>' for tick in ticks)
        right_axis = f'<path d="M {right} {top} L {right} {axis_y}" stroke="#111827" />{right_axis}<text x="{right + 42}" y="{top - 18}" text-anchor="middle" fill="#111827">Absolute count</text>'
    labels_svg = ''.join(f'<text x="{left + (index + .5) * bar_width:.2f}" y="{axis_y + 28}" text-anchor="middle" transform="rotate(35 {left + (index + .5) * bar_width:.2f} {axis_y + 28})">{escape(str(label))}</text>' for index, label in enumerate(labels))
    legend = ''.join(f'<text x="{760 + index * 75}" y="{axis_y + 115}" fill="{color}">{group.title()}</text>' for index, (group, color) in enumerate(SENTIMENT_COLORS.items()))
    limit_svg = ''
    if left_label and right_label:
        limit_svg = f'<text x="{left}" y="{axis_y + 85}">{escape(left_label)}</text><text x="{right}" y="{axis_y + 85}" text-anchor="end">{escape(right_label)}</text>'
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="white" />
<text x="500" y="48" text-anchor="middle" font-size="22">{escape(title)}</text>
<path d="M {left} {top} L {left} {axis_y} L {right} {axis_y}" fill="none" stroke="#39424e" stroke-width="3" />
<g font-size="14">{tick_svg}</g>{''.join(bars)}{''.join(count_labels)}{overlay}<g font-size="14">{labels_svg}</g>{limit_svg}<g font-size="14">{right_axis}</g><g>{legend}</g>
</svg>'''
    with open(output_path, 'w', encoding='utf-8') as plot_file:
        plot_file.write(svg)
    return True


def save_numeric_histogram(dataframe, prefix, title, output_path, labels=None, left_label=None, right_label=None, as_percentage=False, overlay_counts=False):
    column = prefix + '_percentX'
    if column not in dataframe.columns or SENTIMENT_COLUMN not in dataframe.columns:
        return False
    values = pd.to_numeric(dataframe[column], errors='coerce').clip(0, 1)
    return save_histogram(values, dataframe[SENTIMENT_COLUMN], title, output_path, labels or [str(index / 10) for index in range(11)], left_label, right_label, as_percentage=as_percentage, overlay_counts=overlay_counts)


def save_categorical_histogram(dataframe, column, title, output_path, ordered_labels=None, as_percentage=False, show_counts=False, overlay_counts=False):
    if column not in dataframe.columns or SENTIMENT_COLUMN not in dataframe.columns:
        return False
    values = dataframe[column].fillna('Unknown').astype(str)
    labels = [label for label in (ordered_labels or list(dict.fromkeys(values))) if label in set(values)]
    labels.extend(label for label in dict.fromkeys(values) if label not in labels)
    positions = {label: index / max(len(labels) - 1, 1) for index, label in enumerate(labels)}
    counts = [int((values == label).sum()) for label in labels]
    return save_histogram(values.map(positions), dataframe[SENTIMENT_COLUMN], title, output_path, labels, as_percentage=as_percentage, show_counts=show_counts, count_values=counts, overlay_counts=overlay_counts)


def save_one_hot_histogram(dataframe, prefix, title, output_path, as_percentage=False, show_counts=False, overlay_counts=False):
    columns = [column for column in dataframe.columns if column.startswith(prefix)]
    if not columns:
        return False
    labels = [column[len(prefix):].strip() for column in columns]
    response_labels, response_sentiments = [], []
    for _, row in dataframe.iterrows():
        selected = [
            label for column, label in zip(columns, labels)
            if pd.to_numeric(row[column], errors='coerce') == 1
        ]
        for label in selected or ['Unknown']:
            response_labels.append(label)
            response_sentiments.append(row[SENTIMENT_COLUMN])
    temp = pd.DataFrame({'__plot_value': response_labels, SENTIMENT_COLUMN: response_sentiments})
    positive_percentages = {
        label: (
            100 * sum(
                sentiment_group(sentiment) == 'positive'
                for sentiment in temp.loc[temp['__plot_value'] == label, SENTIMENT_COLUMN]
            ) / int((temp['__plot_value'] == label).sum())
            if (temp['__plot_value'] == label).any() else 0
        )
        for label in labels
    }
    labels.sort(key=lambda label: positive_percentages[label])
    return save_categorical_histogram(temp, '__plot_value', title, output_path, ordered_labels=labels, as_percentage=as_percentage, show_counts=show_counts, overlay_counts=overlay_counts)


def save_one_hot_pie_chart(dataframe, prefix, title, output_path):
    columns = [column for column in dataframe.columns if column.startswith(prefix)]
    if not columns:
        return False
    labels = [column[len(prefix):].strip() for column in columns]
    counts = [
        int(pd.to_numeric(dataframe[column], errors='coerce').eq(1).sum())
        for column in columns
    ]
    responses = [(label, count) for label, count in zip(labels, counts) if count]
    if not responses:
        return False

    colors = ['#0f766e', '#2563eb', '#c2410c', '#7c3aed', '#be123c', '#4d7c0f',
              '#0891b2', '#ca8a04', '#db2777', '#4f46e5', '#65a30d', '#ea580c']
    total = sum(count for _, count in responses)
    legend_columns = 2
    legend_rows = math.ceil(len(responses) / legend_columns)
    width = 1320
    height = max(600, 140 + legend_rows * 28)
    center_x, center_y, radius = 300, height / 2, min(235, (height - 70) / 2)
    slices = []
    start_angle = -90
    for index, (_, count) in enumerate(responses):
        end_angle = start_angle + 360 * count / total
        color = colors[index % len(colors)]
        if len(responses) == 1:
            slices.append(f'<circle cx="{center_x}" cy="{center_y:.2f}" r="{radius:.2f}" fill="{color}" />')
        else:
            start_x = center_x + radius * math.cos(math.radians(start_angle))
            start_y = center_y + radius * math.sin(math.radians(start_angle))
            end_x = center_x + radius * math.cos(math.radians(end_angle))
            end_y = center_y + radius * math.sin(math.radians(end_angle))
            large_arc = 1 if end_angle - start_angle > 180 else 0
            slices.append(
                f'<path d="M {center_x} {center_y:.2f} L {start_x:.2f} {start_y:.2f} '
                f'A {radius:.2f} {radius:.2f} 0 {large_arc} 1 {end_x:.2f} {end_y:.2f} Z" '
                f'fill="{color}" stroke="white" stroke-width="1" />'
            )
        start_angle = end_angle

    legend = []
    for index, (label, count) in enumerate(responses):
        column = index // legend_rows
        row = index % legend_rows
        x = 580 + column * 360
        y = 130 + row * 28
        color = colors[index % len(colors)]
        percentage = 100 * count / total
        legend.append(
            f'<rect x="{x}" y="{y - 13}" width="14" height="14" fill="{color}" />'
            f'<text x="{x + 22}" y="{y}" font-size="14">{escape(label)}: {count} ({percentage:.1f}%)</text>'
        )
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="white" />
<text x="{width / 2}" y="42" text-anchor="middle" font-size="22">{escape(title)}</text>
<text x="{width / 2}" y="72" text-anchor="middle" font-size="14">Share of selected responses; a story may contribute to multiple slices</text>
{''.join(slices)}{''.join(legend)}
</svg>'''
    with open(output_path, 'w', encoding='utf-8') as plot_file:
        plot_file.write(svg)
    return True


def save_ternary(dataframe, prefix, component_names, title, output_path):
    columns = [prefix + name for name in component_names]
    if any(column not in dataframe.columns for column in columns) or SENTIMENT_COLUMN not in dataframe.columns:
        return False
    points = []
    for _, row in dataframe.iterrows():
        values = [pd.to_numeric(row[column], errors='coerce') for column in columns]
        if any(pd.isna(value) for value in values):
            continue
        total = sum(values)
        if total <= 0:
            continue
        first, second, third = [value / total for value in values]
        x = 180 + 640 * (second + third / 2)
        y = 590 - 520 * third
        points.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" '
            f'fill="{sentiment_group(row[SENTIMENT_COLUMN]) and SENTIMENT_COLORS[sentiment_group(row[SENTIMENT_COLUMN])] }" opacity="0.72" />'
        )
    if not points:
        return False
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="700" viewBox="0 0 1000 700">
<rect width="100%" height="100%" fill="white" />
<text x="500" y="48" text-anchor="middle" font-size="22">{escape(title)}</text>
<g transform="translate(0 15)">
<path d="M 180 590 L 820 590 L 500 70 Z" fill="none" stroke="#39424e" stroke-width="3" />
<g font-size="16">
<text x="180" y="625" text-anchor="middle">{escape(component_names[0])}</text>
<text x="820" y="625" text-anchor="middle">{escape(component_names[1])}</text>
<text x="500" y="55" text-anchor="middle">{escape(component_names[2])}</text>
</g>
{''.join(points)}
</g>
</svg>'''
    with open(output_path, 'w', encoding='utf-8') as plot_file:
        plot_file.write(svg)
    return True


def save_wordcloud(dataframe, column, title, output_path):
    if column not in dataframe.columns:
        return False
    stop_words = {'about', 'after', 'again', 'also', 'and', 'are', 'been', 'being', 'but', 'can', 'could', 'did', 'for', 'from', 'have', 'how', 'into', 'just', 'more', 'most', 'not', 'our', 'out', 'that', 'the', 'their', 'there', 'they', 'this', 'was', 'were', 'what', 'when', 'where', 'which', 'who', 'will', 'with', 'would', 'you', 'your', 'a', 'an', 'as', 'at', 'be', 'in', 'is', 'it', 'of', 'on', 'or', 'to', 'we', 'i', 'my', 'me', 'ha', 'yet', 'one', 's', 'nt'}
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", ' '.join(dataframe[column].dropna().astype(str)).lower())
    frequencies = Counter(word for word in words if word not in stop_words and len(word) > 1)
    top_words = frequencies.most_common(50)
    if not top_words:
        return False
    colors = ['#0f766e', '#2563eb', '#c2410c', '#7c3aed', '#be123c', '#4d7c0f']
    maximum = top_words[0][1]
    positions = [(120 + index * 137 % 760, 130 + index * 83 % 430) for index in range(len(top_words))]
    word_svg = ''.join(f'<text x="{x}" y="{y}" text-anchor="middle" font-size="{10 + int(40 * count / maximum)}" fill="{colors[index % len(colors)]}" opacity="0.82">{escape(word)}</text>' for index, ((word, count), (x, y)) in enumerate(zip(top_words, positions)))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="650" viewBox="0 0 900 650"><rect width="100%" height="100%" fill="white" /><text x="450" y="48" text-anchor="middle" font-size="22">{escape(title)}</text>{word_svg}</svg>'
    with open(output_path, 'w', encoding='utf-8') as plot_file:
        plot_file.write(svg)
    return True


def markdown_line_breaks(value):
    return re.sub(r'\r?\n', '  \n', str(value))


def html_line_breaks(value):
    return '<br>'.join(escape(str(value)).splitlines())


def html_color_square(color):
    return f'<span style="display:inline-block;width:10px;height:10px;background-color:{escape(color)};border:1px solid #444;"></span>'


def html_information_line(label, value, color=None):
    color_marker = f'{html_color_square(color)} ' if color else ''
    return f'<p style="margin:0;"><strong>{escape(label)}</strong>: {color_marker}{html_line_breaks(value)}</p>'


def story_value(row, column):
    value = row.get(column, '') if row is not None else ''
    return '' if pd.isna(value) else value


os.makedirs(output_dir, exist_ok=True)
plot_specs = []


def add_plot(filename, title, writer):
    if writer(os.path.join(output_dir, filename)):
        plot_specs.append((title, filename))


add_plot('histogram_1_3.svg', '1.3 Experience sentiment histogram', lambda path: save_categorical_histogram(df, SENTIMENT_COLUMN, SENTIMENT_COLUMN, path, ['Very positive', 'Positive', 'Neutral', 'Negative', 'Very negative']))
numeric_questions = [
    ('2.1 In the experience you shared, what matters most are...', 'histogram_2_1.svg', 'Values and traditions', 'Change and innovation'),
    ('2.2 In the experience you shared, others behave...', 'histogram_2_2.svg', 'As expected', 'Unusually'),
    ('2.3 In the experience you shared, everybody is treated ...', 'histogram_2_3.svg', "The same but it's not ok", "Differently but it's not ok"),
    ('2.4 In the experience you shared, you feel the government...', 'histogram_2_4.svg', 'Interferes too much', "Doesn't care at all"),
]
for prefix, filename, left_label, right_label in numeric_questions:
    add_plot(filename, f'{prefix} histogram', lambda path, prefix=prefix, left_label=left_label, right_label=right_label: save_numeric_histogram(df, prefix, prefix, path, left_label=left_label, right_label=right_label, as_percentage=True, overlay_counts=True))

ternary_questions = [
    ('3.1 The experience you shared relates to...', ['The future', 'The present', 'The past'], 'triangle_3_1.svg'),
    ('3.2 The experience you shared relates to...', ['Europe', 'Your region', 'Your country'], 'triangle_3_2.svg'),
    ('3.3 In the experience you shared, democracy shows up as...', ['I want politicians to take action', 'I want to be left alone ', 'I want to take action'], 'triangle_3_3.svg'),
    ('3.4 In the experience you shared, your concern is...', ['We move backwards', 'Nothing changes', 'Everything is changing '], 'triangle_3_4.svg'),
]
for prefix, components, filename in ternary_questions:
    add_plot(filename, f'{prefix} ternary plot',
             lambda path, prefix=prefix, components=components: save_ternary(
                 df, prefix + '_', components, prefix, path))

age_order = ['Under 16 years old', '16 - 24', '25 - 34', '35 - 54', '55 - 65', 'over 65']
add_plot('histogram_6_3.svg', '6.3 Experience frequency histogram', lambda path: save_categorical_histogram(df, '6.3 The experience you described was...', '6.3 The experience you described was...', path, ['not sure', 'a one time occurrence', 'rare but it happens from time to time', 'somewhat common', 'very common'], as_percentage=True, show_counts=True, overlay_counts=True))
add_plot('histogram_6_4.svg', '6.4 Experience origin histogram', lambda path: save_one_hot_histogram(df, country_prefix, country_prefix, path, as_percentage=True, show_counts=True, overlay_counts=True))
add_plot('pie_6_4.svg', '6.4 My experience is from... pie chart', lambda path: save_one_hot_pie_chart(df, country_prefix, '6.4 My experience is from...', path))
add_plot('pie_1_2.svg', '1.2 What you described relates mainly to... pie chart', lambda path: save_one_hot_pie_chart(df, category_prefix, '1.2 What you described relates mainly to...', path))
add_plot('histogram_6_6.svg', '6.6 Age histogram', lambda path: save_categorical_histogram(df, '6.6 I am ...', '6.6 I am ...', path, age_order, as_percentage=True, show_counts=True, overlay_counts=True))
add_plot('histogram_6_5.svg', '6.5 Identity histogram', lambda path: save_categorical_histogram(df, '6.5 I identify as...', '6.5 I identify as...', path, as_percentage=True, show_counts=True, overlay_counts=True))
for column, title, filename in [('EU is like', '5.1 For me, the EU is like...', 'wordcloud_5_1.svg'), ('Europe is like', '5.2 For me, Europe is like...', 'wordcloud_5_2.svg'), ('Democracy is like', '5.3 For me, democracy is like...', 'wordcloud_5_3.svg'), ('Who should hear', '6.1 Who should hear your story?', 'wordcloud_6_1.svg'), ('Question', '6.2 If you could ask one question to people in power, what would it be?', 'wordcloud_6_2.svg')]:
    add_plot(filename, f'{title} word cloud', lambda path, column=column, title=title: save_wordcloud(df, column, title, path))

category_columns = [column for column in df.columns if column.startswith(category_prefix)]
cat_stories = {column.split('_', 1)[1]: df[df[column] == 1][['Title', 'Content']].to_dict('records') for column in category_columns}
cat_counts = {cat: len(records) for cat, records in cat_stories.items()}
sorted_cats = sorted(cat_counts.items(), key=lambda item: item[1], reverse=True)
all_story_records = df[['Title', 'Content']].drop_duplicates().to_dict('records')
story_ids = {(story['Title'], story['Content']): index for index, story in enumerate(all_story_records, 1)}
story_categories = {}
for category, records in cat_stories.items():
    for story in records:
        story_categories.setdefault((story['Title'], story['Content']), []).append(category)
story_indexed = []
for story in all_story_records:
    mask = (df['Title'] == story['Title']) & (df['Content'] == story['Content'])
    story_indexed.append({'id': story_ids[(story['Title'], story['Content'])], 'Title': story['Title'], 'Content': story['Content'], 'row': df[mask].iloc[0]})

original_content_column = '1. Please describe a recent experience of you in our society: Something that is important to you and you would tell a good friend. Share your experience here in a couple of sentences. The experience can be positive or negative. There are no right or wrong answers.'
original_title_column = '1.1 What title would you give your experience?'
generated_at = datetime.now().astimezone().isoformat(sep=' ', timespec='seconds')
with open(os.path.join(output_dir, 'stories.md'), 'w', encoding='utf-8') as report:
    report.write('![Storyboard header](../images/Header.png)\n\n')
    report.write('![Eurosense logo](../images/LOGO%20EUROSENSE_POWERED.png)\n\n')
    report.write(f'Storyboard\n\nGenerated on: {generated_at}\n\n')
    age_color_key = '; '.join(
        f'{html_color_square(color)} {escape(age)}'
        for age, color in AGE_COLORS.items()
    )
    sentiment_color_key = '; '.join(
        f'{html_color_square(color)} {group.title()}'
        for group, color in SENTIMENT_COLORS.items()
    )
    report.write(
        f'<p>Age range colors: {age_color_key}. '
        f'Sentiment colors: {sentiment_color_key}.</p>\n\n'
    )
    report.write('Selection criteria:\n')
    report.write(f"- Selected categories: {', '.join(selected_categories) if selected_categories else 'All'}\n")
    report.write(f"- Selected IDs: {', '.join(selected_ids) if selected_ids else 'All'}\n")
    report.write(f"- Category/ID operator: {category_id_operator}\n")
    report.write(f"- Selected age ranges: {', '.join(selected_ages) if selected_ages else 'All'}\n")
    report.write(f"- Selected 3.1 dominant corners: {', '.join(selected_3_1_corners) if selected_3_1_corners else 'All'}\n")
    report.write(f"- Selected countries: {', '.join(selected_countries) if selected_countries else 'All'}\n")
    report.write('\n')
    report.write('# Story summary\n\n')
    report.write(f'Unique stories found: {len(story_ids)}\n\n')
    report.write(f'Total number of category assignments: {sum(cat_counts.values())}\n\n')
    report.write('<div style="page-break-after: always;"></div>')
    report.write('# Categories sorted by story count:\n\n')
    for category, count in sorted_cats:
        report.write(f'{category}: {count} stories\n\n')
    report.write('# Plots\n\n')
    for title, filename in plot_specs:
        report.write(f'## {title}\n\n![{title}]({filename})\n\n')
        if filename == 'histogram_6_4.svg':
            for column in df.columns:
                if column.startswith(country_prefix):
                    count = int(df[column].fillna(0).sum())
                    if count:
                        report.write(f'- {column[len(country_prefix):]}: {count} stories\n')
            report.write('\n')
    report.write('# All unique stories with their number and full text:\n\n')
    for story in sorted(story_indexed, key=lambda item: item['id']):
        row = story['row']
        language = story_value(row, 'meta_selected_language')
        sentiment = story_value(row, SENTIMENT_COLUMN)
        sentiment_color = SENTIMENT_COLORS[sentiment_group(sentiment)]
        age_range = story_value(row, age_column)
        age_color = AGE_COLORS.get(str(age_range).strip(), AGE_COLORS['Unknown'])
        original_title = story_value(row, original_title_column)
        key = (story['Title'], story['Content'])
        metadata = [
            ('Origin', ', '.join(column[len(country_prefix):] for column in df.columns if column.startswith(country_prefix) and row.get(column) == 1)),
            ('Age range', age_range),
            ('Sentiment', sentiment),
            ('Language', story_value(row, 'meta_selected_language')),
            ('Original story ID', story_value(row, 'id')),
            ('Unique identifier', story_value(row, 'meta_ID')),
            ('EU is like', story_value(row, 'EU is like')),
            ('Europe is like', story_value(row, 'Europe is like')),
            ('Democracy is like', story_value(row, 'Democracy is like')),
            ('Who should hear this', story_value(row, 'Who should hear')),
            ('Question', story_value(row, 'Question')),
            ('This story also appears in', ', '.join(story_categories.get(key, []))),
        ]
        original_content = ''
        if str(language).lower() not in ('', 'en', 'english'):
            original_content = (
                f'<br><br><strong>ORIGINAL ({escape(str(language))})</strong><br>'
                f'<strong>{html_line_breaks(original_title)}</strong><br>'
                f'{html_line_breaks(story_value(row, original_content_column))}'
            )
        field_colors = {'Age range': age_color, 'Sentiment': sentiment_color}
        information = ''.join(
            html_information_line(label, value, field_colors.get(label))
            for label, value in metadata
        )
        report.write(
            '<div style="page-break-inside:avoid;break-inside:avoid;">'
            f'<h2 style="page-break-after:avoid;break-after:avoid;">{story["id"]}. {escape(str(story["Title"]).strip())}</h2>'
            '<table style="width:100%;table-layout:fixed;border-collapse:collapse;page-break-before:avoid;break-before:avoid;page-break-inside:avoid;break-inside:avoid;">'
            '<tr style="page-break-inside:avoid;break-inside:avoid;">'
            '<td style="width:60%;vertical-align:top;padding:10px;border:1px solid #ccc;">'
            f'{html_line_breaks(story["Content"])}{original_content}'
            '</td>'
            '<td style="width:40%;vertical-align:top;padding:10px;border:1px solid #ccc;">'
            f'<strong>Story information</strong>{information}'
            '</td></tr></table></div>\n\n'
        )

print(f'Generated on: {generated_at}')
print(f'Unique stories found: {len(story_ids)}')
