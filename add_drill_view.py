# Add the ai_drill_review_view function to views.py
view_code = '''

@login_required
def ai_drill_review_view(request):
    """View for coaches to review, edit, and save AI-generated drills."""
    if not user_is_coach(request.user):
        raise PermissionDenied

    ai_drill = {
        'title': 'Serve and Receive Challenge',
        'description': 'Players serve to zones, receivers must pass to target. Rotate after each serve. Focus: accuracy and communication.'
    }

    if request.method == 'POST':
        form = DrillForm(request.POST)
        if form.is_valid():
            drill = form.save(commit=False)
            drill.created_by = request.user
            drill.is_ai_generated = True
            drill.save()
            messages.success(request, 'Drill saved successfully!')
            return redirect('ai_drill_review')
    else:
        form = DrillForm(initial=ai_drill)

    return render(request, 'myapp1/ai_drill_review.html', {
        'form': form,
        'ai_drill': ai_drill,
    })
'''

with open('myapp1/views.py', 'a') as f:
    f.write(view_code)
print('View added successfully')