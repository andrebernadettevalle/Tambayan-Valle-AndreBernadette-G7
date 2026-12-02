from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from .models import Listing
from .forms import ListingForm

User = get_user_model()


class ListingTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user_a = User.objects.create_user(
            username='resident_a',
            email='a@example.com',
            password='StrongPassword123!',
        )
        self.user_b = User.objects.create_user(
            username='resident_b',
            email='b@example.com',
            password='StrongPassword123!',
        )
        self.listing = Listing.objects.create(
            owner=self.user_a,
            title='Weekend Math Tutoring',
            listing_type='offer',
            category='tutoring',
            description='Free algebra and geometry review for high school students.',
            location='Purok 3, Barangay Poblacion',
            status='open',
        )

    def test_root_url_redirects(self):
        response = self.client.get('/')
        self.assertIn(response.status_code, (301, 302))

    def test_authenticated_listing_list_and_detail(self):
        self.client.force_login(self.user_a)
        list_resp = self.client.get(reverse('listing-list'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'Weekend Math Tutoring')

        detail_resp = self.client.get(reverse('listing-detail', args=[self.listing.pk]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'Purok 3, Barangay Poblacion')

    def test_unauthenticated_user_redirected_from_protected_views(self):
        resp = self.client.get(reverse('listing-list'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('login', resp.url)

    def test_create_listing_via_view(self):
        self.client.force_login(self.user_a)
        resp = self.client.post(reverse('listing-create'), {
            'title': 'Cordless Drill Lending',
            'listing_type': 'offer',
            'category': 'tools',
            'description': 'Available on weekends with charger and battery pack.',
            'location': 'Sitio Malipayon',
        })
        self.assertEqual(resp.status_code, 302)
        created = Listing.objects.get(title='Cordless Drill Lending')
        self.assertEqual(created.owner, self.user_a)
        self.assertEqual(created.status, 'open')

    def test_form_rejects_short_title_and_description(self):
        form = ListingForm(
            data={
                'title': 'Hi',
                'listing_type': 'offer',
                'category': 'other',
                'description': 'Short',
                'location': 'Purok 1',
            },
            user=self.user_a,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('title', form.errors)
        self.assertIn('description', form.errors)

    def test_duplicate_open_title_blocked_by_form_and_db_constraint(self):
        form = ListingForm(
            data={
                'title': 'weekend math tutoring',
                'listing_type': 'offer',
                'category': 'tutoring',
                'description': 'Duplicate open listing attempt with enough detail.',
                'location': 'Purok 3',
            },
            user=self.user_a,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('title', form.errors)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Listing.objects.create(
                    owner=self.user_a,
                    title='Weekend Math Tutoring',
                    listing_type='offer',
                    category='tutoring',
                    description='Another open listing with identical title.',
                    location='Purok 3',
                    status='open',
                )

    def test_non_owner_cannot_update_or_delete_listing(self):
        self.client.force_login(self.user_b)

        update_resp = self.client.post(reverse('listing-update', args=[self.listing.pk]), {
            'title': 'Hacked Title Attempt',
            'listing_type': 'offer',
            'category': 'tutoring',
            'description': 'Unauthorized edit attempt description.',
            'location': 'Elsewhere',
            'status': 'open',
        })
        self.assertEqual(update_resp.status_code, 302)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.title, 'Weekend Math Tutoring')

        delete_resp = self.client.post(reverse('listing-delete', args=[self.listing.pk]))
        self.assertEqual(delete_resp.status_code, 302)
        self.assertTrue(Listing.objects.filter(pk=self.listing.pk).exists())

    def test_owner_can_update_and_delete_own_listing(self):
        self.client.force_login(self.user_a)

        update_resp = self.client.post(reverse('listing-update', args=[self.listing.pk]), {
            'title': 'Weekday Math Tutoring',
            'listing_type': 'offer',
            'category': 'tutoring',
            'description': 'Updated schedule to weekday afternoons.',
            'location': 'Purok 3, Barangay Poblacion',
            'status': 'fulfilled',
        })
        self.assertEqual(update_resp.status_code, 302)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.title, 'Weekday Math Tutoring')
        self.assertEqual(self.listing.status, 'fulfilled')

        delete_resp = self.client.post(reverse('listing-delete', args=[self.listing.pk]))
        self.assertEqual(delete_resp.status_code, 302)
        self.assertFalse(Listing.objects.filter(pk=self.listing.pk).exists())

    def test_search_and_category_filtering(self):
        Listing.objects.create(
            owner=self.user_b,
            title='Garden Pruning Shears',
            listing_type='offer',
            category='household',
            description='Clean shears available for neighborhood yard work.',
            location='Purok 5',
            status='open',
        )
        self.client.force_login(self.user_a)
        resp = self.client.get(reverse('listing-list'), {'category': 'household', 'q': 'Shears'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Garden Pruning Shears')
        self.assertNotContains(resp, 'Weekend Math Tutoring')

    def test_pagination_splits_listings_across_pages(self):
        for i in range(12):
            Listing.objects.create(
                owner=self.user_a,
                title=f'Community Item {i}',
                listing_type='offer',
                category='other',
                description=f'Detailed description for community item number {i}.',
                location='Barangay Hall',
                status='open',
            )
        self.client.force_login(self.user_a)
        page1 = self.client.get(reverse('listing-list'))
        page2 = self.client.get(reverse('listing-list'), {'page': 2})
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(page2.status_code, 200)
        self.assertTrue(page1.context['page_obj'].has_next())
        self.assertTrue(page2.context['page_obj'].has_previous())