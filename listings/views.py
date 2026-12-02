from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from .models import Listing
from .forms import ListingForm


@login_required
def listing_list(request):
    listings_qs = Listing.objects.select_related('owner').all()

    query = request.GET.get('q', '').strip()
    listing_type = request.GET.get('type', '').strip()
    category = request.GET.get('category', '').strip()
    status = request.GET.get('status', '').strip()

    if query:
        listings_qs = listings_qs.filter(
            Q(title__icontains=query) |
            Q(description__icontains=query) |
            Q(location__icontains=query)
        )
    if listing_type:
        listings_qs = listings_qs.filter(listing_type=listing_type)
    if category:
        listings_qs = listings_qs.filter(category=category)
    if status:
        listings_qs = listings_qs.filter(status=status)

    paginator = Paginator(listings_qs, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    query_params = request.GET.copy()
    query_params.pop('page', None)
    querystring = query_params.urlencode()

    context = {
        'listings': page_obj,
        'page_obj': page_obj,
        'querystring': querystring,
        'query': query,
        'selected_type': listing_type,
        'selected_category': category,
        'selected_status': status,
        'type_choices': Listing.LISTING_TYPE_CHOICES,
        'category_choices': Listing.CATEGORY_CHOICES,
        'status_choices': Listing.STATUS_CHOICES,
    }
    return render(request, 'listings/listing_list.html', context)


@login_required
def my_listings(request):
    listings_qs = Listing.objects.select_related('owner').filter(owner=request.user)
    paginator = Paginator(listings_qs, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'listings': page_obj,
        'page_obj': page_obj,
    }
    return render(request, 'listings/my_listings.html', context)


@login_required
def listing_detail(request, pk):
    listing = get_object_or_404(Listing.objects.select_related('owner'), pk=pk)
    return render(request, 'listings/listing_detail.html', {'listing': listing})


@login_required
def listing_create(request):
    if request.method == 'POST':
        form = ListingForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                with transaction.atomic():
                    listing = form.save(commit=False)
                    listing.owner = request.user
                    listing.save()
            except IntegrityError:
                messages.error(request, "You already have an open listing with this title.")
            else:
                messages.success(request, "Your listing has been posted!")
                return redirect('listing-detail', pk=listing.pk)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ListingForm(user=request.user)
    return render(request, 'listings/listing_form.html', {'form': form, 'action': 'Post New Listing'})


@login_required
def listing_update(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    is_admin = getattr(request.user, 'role', '') == 'admin'
    if listing.owner != request.user and not is_admin:
        messages.error(request, "You can only edit your own listings.")
        return redirect('listing-detail', pk=listing.pk)

    if request.method == 'POST':
        form = ListingForm(request.POST, instance=listing, user=listing.owner)
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
            except IntegrityError:
                messages.error(request, "Another open listing already uses this title.")
            else:
                messages.success(request, "Listing updated successfully.")
                return redirect('listing-detail', pk=listing.pk)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ListingForm(instance=listing, user=listing.owner)
    return render(request, 'listings/listing_form.html', {'form': form, 'action': 'Edit Listing', 'listing': listing})


@login_required
def listing_delete(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    is_admin = getattr(request.user, 'role', '') == 'admin'
    if listing.owner != request.user and not is_admin:
        messages.error(request, "You do not have permission to delete this listing.")
        return redirect('listing-detail', pk=listing.pk)

    if request.method == 'POST':
        with transaction.atomic():
            listing.delete()
        messages.success(request, "Listing deleted.")
        return redirect('listing-list')
    return render(request, 'listings/listing_confirm_delete.html', {'listing': listing})